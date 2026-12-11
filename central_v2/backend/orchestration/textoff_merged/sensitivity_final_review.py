"""Bind one sensitized preview to its Level I or Check and Final versions."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image

from central_v2.backend.state.catalog import build_catalog
from central_v2.backend.state.manga_state import resolve_manga
from .comparison import comparison_pairs, pair_version
from .final_consolidated import read_final_page
from .sensitivity_preview import parse_percent, preview_bytes

FIELDS = ("provider", "manga", "chapter", "page", "comparison_version", "sensitivity")
IMAGE_ROUTE = "/api/textoff/sensitivity/final/image"


def inspect(payload: dict, output_root: Path) -> dict:
    if (not isinstance(payload, dict) or set(payload) not in (set(FIELDS), {*FIELDS, "mode"})
            or any(not isinstance(payload[key], str) or not payload[key]
                   or len(payload[key]) > 240 for key in FIELDS)
            or payload.get("mode", "level1") not in {"level1", "check"}):
        raise ValueError("Seleção sensibilizada inválida.")
    chapter, page = payload["chapter"], payload["page"]
    if any(Path(item).name != item or item in {".", ".."} for item in (chapter, page)):
        raise ValueError("Capítulo ou página inválidos.")
    if Path(page).suffix.lower() != ".png":
        raise ValueError("A aplicação sensibilizada requer uma página PNG.")
    if payload["manga"] not in build_catalog(output_root).get(payload["provider"], []):
        raise ValueError("Obra fora do catálogo.")
    percent = parse_percent(payload["sensitivity"])
    manga = resolve_manga(output_root, payload["provider"], payload["manga"]).resolve()
    check = payload.get("mode") == "check"
    pair = next((item for item in comparison_pairs(manga, chapter, "1", check=check)
                 if item["name"] == page), None)
    if pair is None or pair_version(pair) != payload["comparison_version"]:
        raise ValueError("PROPOSTA_OBSOLETA: resultado do Auto-Cleaner mudou.")
    candidate = preview_bytes(pair, percent)
    candidate_hash = sha256(candidate).hexdigest()
    with Image.open(BytesIO(candidate)) as image:
        if image.format != "PNG":
            raise ValueError("A prévia sensibilizada não é PNG.")
        size = image.size
    current, current_path, final_hash = read_final_page(manga, chapter, page)
    with Image.open(current_path) as image:
        if image.size != size:
            raise ValueError("Dimensões diferentes da página no Consolidado Final.")
    if pair_version(pair) != payload["comparison_version"]:
        raise ValueError("PROPOSTA_OBSOLETA: resultado do Auto-Cleaner mudou.")
    binding = {**payload, "candidate_sha256": candidate_hash,
               "current_sha256": current["sha256"], "final_manifest_sha256": final_hash}
    version = sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()
    query = {**payload, "version": version}
    return {**payload, "version": version, "percent": percent,
            "candidate_sha256": candidate_hash, "current_sha256": current["sha256"],
            "current_origin": current.get("origin"), "final_manifest_sha256": final_hash,
            "same_as_current": candidate_hash == current["sha256"],
            "width": size[0], "height": size[1],
            "current_image_url": IMAGE_ROUTE + "?" + urlencode({**query, "side": "current"}),
            "candidate_image_url": IMAGE_ROUTE + "?" + urlencode({**query, "side": "candidate"})}


def review_image(query: dict, output_root: Path) -> bytes:
    payload = {key: (query.get(key) or [""])[0] for key in FIELDS}
    if (query.get("mode") or [""])[0]:
        payload["mode"] = query["mode"][0]
    expected, side = (query.get("version") or [""])[0], (query.get("side") or [""])[0]
    if not expected or side not in {"current", "candidate"}:
        raise ValueError("Prévia inválida.")
    review = inspect(payload, output_root)
    if review["version"] != expected:
        raise ValueError("PROPOSTA_OBSOLETA: compare novamente.")
    manga = resolve_manga(output_root, payload["provider"], payload["manga"]).resolve()
    if side == "current":
        _row, path, _hash = read_final_page(manga, payload["chapter"], payload["page"])
        content = path.read_bytes()
        expected_hash = review["current_sha256"]
    else:
        pair = next(item for item in comparison_pairs(manga, payload["chapter"], "1",
                    check=payload.get("mode") == "check")
                    if item["name"] == payload["page"])
        content = preview_bytes(pair, review["percent"])
        expected_hash = review["candidate_sha256"]
    if sha256(content).hexdigest() != expected_hash:
        raise ValueError("PROPOSTA_OBSOLETA: imagem mudou durante a leitura.")
    return content
