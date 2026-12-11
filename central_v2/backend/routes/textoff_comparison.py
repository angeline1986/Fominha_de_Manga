"""Read-only Auto-Cleaner comparison endpoints."""
import mimetypes
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .response import RouteResponse
from .textoff_merged import _context, _json, _value
from central_v2.backend.state.manga_state import resolve_manga
from central_v2.backend.orchestration.textoff_merged.comparison import (
    comparison_pairs, comparison_triplets, pair_version, triplet_version,
)
from central_v2.backend.orchestration.textoff_merged.final_comparison import comparison_quads, quad_version
from central_v2.backend.orchestration.textoff_merged.residue_occurrences import (
    MANIFEST_NAME, occurrence_counts_for_step, read_manifest,
)
from central_v2.backend.orchestration.textoff_merged.stages import stage_chapter
from central_v2.backend.orchestration.textoff_merged.auto_cleaner_check import check_occurrence_counts
from .special_degrade_review import degrade_comparison_response
from central_v2.backend.orchestration.textoff_merged.sensitivity_preview import preview_bytes
from central_v2.backend.orchestration.textoff_merged.special_smooth_review import (
    suave_comparison_response,
)
from central_v2.backend.orchestration.textoff_merged.special_styled_review import (
    artistico_comparison_response,
)


def comparison_response(query: dict, output_root: Path, *, image=False) -> RouteResponse:
    if (_value(query, "comparisonMode") == "solid" and _value(query, "scope") == "solid"
            and _value(query, "step") == "solid"):
        from .solid_comparison import response as solid_response
        return solid_response(query, output_root, image=image)
    if (_value(query, "comparisonMode") == "degrade" and _value(query, "scope") == "degrade"
            and _value(query, "step") == "degrade"):
        return degrade_comparison_response(query, output_root, image=image)
    if (_value(query, "comparisonMode") == "suave" and _value(query, "scope") == "suave"
            and _value(query, "step") == "suave"):
        return suave_comparison_response(query, output_root, image=image)
    if (_value(query, "comparisonMode") == "artistico" and _value(query, "scope") == "artistico"
            and _value(query, "step") == "artistico"):
        return artistico_comparison_response(query, output_root, image=image)
    try:
        provider, name = _context(query, output_root)
        manga = resolve_manga(output_root, provider, name)
        chapter, step = _value(query, "chapter"), _value(query, "step")
        layout = _value(query, "layout")
        triptych = layout == "triptych" and step in {"1", "2"}
        quad = layout == "quad" and step == "1" and _value(query, "comparisonMode") == "before_after"
        check_mode = step == "1" and _value(query, "comparisonMode") == "check"
        pairs = (comparison_quads(manga, chapter) if quad else
                 comparison_triplets(manga, chapter) if triptych else
                 comparison_pairs(manga, chapter, step, check=check_mode))
        if not image:
            document = {"provider": provider, "obra": name, "capitulo": chapter}
            if _value(query, "scope") == "check":
                counts = check_occurrence_counts(manga, document, chapter, pairs)
            else:
                manifest_path = stage_chapter(manga, "RESIDUE_OCCURRENCES", chapter,
                                              read_legacy=False) / MANIFEST_NAME
                counts = occurrence_counts_for_step(read_manifest(manifest_path, document), step)
            return RouteResponse(200, _json({
                "pages": [_page_response(index, pair, counts, triptych, quad)
                          for index, pair in enumerate(pairs)],
                "experimental": step in {"3", "4"},
            }))
        side, index = _value(query, "side"), _value(query, "page")
        sensitivity = (side == "sensitized" and step == "1" and layout == "pair"
                       and _value(query, "comparisonMode") == "level1")
        allowed_sides = ({"original", "level1", "level2", "final"} if quad else
                         {"original", "level1", "level2"} if triptych else {"before", "after"})
        if (side not in allowed_sides and not sensitivity) or not isinstance(index, str) or not index.isdecimal():
            raise ValueError("Imagem de comparação inválida.")
        number = int(index)
        version = _value(query, "version")
        pair = None
        version_for = quad_version if quad else triplet_version if triptych else pair_version
        if number < len(pairs) and version == version_for(pairs[number]):
            pair = pairs[number]
        else:
            # A version is bound to the image pair and also tolerates clients
            # that number page IDs from 1 instead of 0.
            matches = [(ordinal, item) for ordinal, item in enumerate(pairs)
                       if version == version_for(item)]
            if len(matches) != 1:
                raise ValueError("Resultado indisponível ou desatualizado.")
            ordinal, pair = matches[0]
            if number != ordinal + 1:
                raise ValueError("Resultado indisponível ou desatualizado.")
        if sensitivity:
            try:
                percent = Decimal(_value(query, "sensitivity"))
            except (InvalidOperation, TypeError):
                raise ValueError("Sensibilidade inválida.") from None
            if (not percent.is_finite() or percent < Decimal("0.5") or percent > Decimal("20")
                    or percent * 2 != int(percent * 2)):
                raise ValueError("Sensibilidade fora do intervalo permitido.")
            return RouteResponse(200, preview_bytes(pair, float(percent)), "image/png")
        path = pair[side]
        if path is None:
            raise ValueError("Consolidado Final indisponível.")
        return RouteResponse(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] or "image/png")
    except (ValueError, TypeError):
        return RouteResponse(404, _json({"error": "Comparação indisponível para este capítulo e passo."}))
    except (OSError, RuntimeError):
        return RouteResponse(500, _json({"error": "Não foi possível carregar a comparação."}))


def _page_response(index: int, page: dict, counts: dict, triptych: bool, quad: bool) -> dict:
    version = quad_version(page) if quad else triplet_version(page) if triptych else pair_version(page)
    result = {"id": str(index), "name": page["name"], "version": version,
              "residue_occurrence_count": counts.get(page["name"], 0)}
    if triptych or quad:
        result.update({"level2_status": page["level2_status"],
                       "level2_chapter_status": page["level2_chapter_status"]})
    if quad:
        result["final_available"] = page["final"] is not None
    return result
