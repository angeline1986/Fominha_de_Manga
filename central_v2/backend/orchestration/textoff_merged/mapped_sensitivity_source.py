"""Resolve one persisted balloon candidate to its immutable source coordinates."""
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image

from central_v2.backend.state.catalog import build_catalog
from central_v2.backend.state.manga_state import resolve_manga
from central_v2.backend.state.work_layout import merge_root
from .auto_cleaner_check import load_check_page
from .auto_cleaner_check_geometry import _mapear_page_name
from .comparison import comparison_pairs
from .level3_source import mapear_input_image
from .sensitivity_preview import parse_percent
from .stages import LEVEL3, stage_chapter
from .transparent_check_adapter import REPORT, STAGE, load_suggestions

FIELDS = ("provider", "manga", "chapter", "source", "origin", "candidate", "sensitivity")


def resolve(payload: dict, output_root: Path) -> dict:
    if (not isinstance(payload, dict) or set(payload) != set(FIELDS)
            or any(not isinstance(payload[key], str) or not payload[key]
                   or len(payload[key]) > 240 for key in FIELDS)):
        raise ValueError("Seleção de balão inválida.")
    for key in ("chapter", "source", "candidate"):
        value = payload[key]
        if Path(value).name != value or value in {".", ".."}:
            raise ValueError("Identificador de balão inválido.")
    if payload["origin"] not in {"mapear", "transparent", "check"}:
        raise ValueError("Origem de balão inválida.")
    if payload["manga"] not in build_catalog(output_root).get(payload["provider"], []):
        raise ValueError("Obra fora do catálogo.")
    percent = parse_percent(payload["sensitivity"])
    manga = resolve_manga(output_root, payload["provider"], payload["manga"]).resolve()
    chapter, source = payload["chapter"], payload["source"]
    if payload["origin"] == "mapear":
        report_path = stage_chapter(manga, LEVEL3, chapter) / "json/styled-balloon-report.json"
        document = json.loads(report_path.read_text(encoding="utf-8"))
        page = next((item for item in document.get("pages", []) if item.get("source") == source), None)
        candidates = page.get("styled_balloon_candidates", []) if page else []
        if not payload["candidate"].isdecimal() or int(payload["candidate"]) >= len(candidates):
            raise ValueError("Balão não consta do relatório Mapear.")
        item = candidates[int(payload["candidate"])]
        if not isinstance(item, dict):
            raise ValueError("Balão não consta do relatório Mapear.")
        page_name = _mapear_page_name(source)
        analyzed = mapear_input_image(manga, chapter, source)
        if analyzed is None:
            raise ValueError("Imagem analisada pelo Mapear indisponível.")
    elif payload["origin"] == "transparent":
        page_name = _mapear_page_name(source)
        item = next((row for row in load_suggestions(manga, chapter)
                     if row["id"] == payload["candidate"] and row["page"] == page_name), None)
        if item is None:
            raise ValueError("Balão transparente não consta do relatório.")
        report_path = stage_chapter(manga, STAGE, chapter, read_legacy=False) / REPORT
        analyzed = mapear_input_image(manga, chapter, source)
        if analyzed is None:
            raise ValueError("Imagem analisada pelo Mapear indisponível.")
    else:
        pairs = comparison_pairs(manga, chapter, "1")
        pair = next((row for row in pairs if row["name"] == source), None)
        if pair is None:
            raise ValueError("Página fora do Auto-Cleaner Check.")
        document = {"provider": payload["provider"], "obra": payload["manga"], "capitulo": chapter}
        check_page = load_check_page(manga, document, chapter, source, pairs)
        item = next((row for row in check_page["occurrences"]
                     if row["id"] == payload["candidate"]), None)
        if item is None:
            raise ValueError("Área não consta do Auto-Cleaner Check.")
        report_path = None
        page_name, analyzed = source, pair["after"]
    original = merge_root(manga) / chapter / page_name
    if (original.suffix.lower() != ".png" or not original.is_file()
            or not original.resolve().is_relative_to(manga)
            or not analyzed.is_file() or not analyzed.resolve().is_relative_to(manga)):
        raise ValueError("Imagem de origem indisponível.")
    with Image.open(original) as image:
        width, height = image.size
    with Image.open(analyzed) as image:
        if image.size != (width, height):
            raise ValueError("Imagem analisada tem dimensões divergentes.")
    raw = item.get("bbox") if isinstance(item, dict) else None
    if payload["origin"] == "mapear":
        if not isinstance(raw, list) or len(raw) != 4:
            raise ValueError("Área mapeada inválida.")
        x, y, w, h = raw
        box = (x, y, x + w, y + h) if all(type(v) is int for v in raw) else None
    else:
        normalized = item.get("box" if payload["origin"] == "transparent" else "box_normalized") if isinstance(item, dict) else None
        box = (round(normalized["left"] * width), round(normalized["top"] * height),
               round((normalized["left"] + normalized["width"]) * width),
               round((normalized["top"] + normalized["height"]) * height)) if isinstance(normalized, dict) else None
    if (box is None or any(type(v) not in {int, float} for v in box)
            or not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height)):
        raise ValueError("Área mapeada fora da imagem.")
    box = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError("Área mapeada vazia.")
    return {"manga_path": manga, "page": page_name, "original": original,
            "analyzed": analyzed, "box": box, "percent": percent,
            "report_sha256": sha256(report_path.read_bytes() if report_path else
                json.dumps(check_page, sort_keys=True).encode()).hexdigest(),
            "source_sha256": sha256(original.read_bytes()).hexdigest()}
