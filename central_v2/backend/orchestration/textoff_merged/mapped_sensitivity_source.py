"""Resolve one persisted balloon candidate to its immutable source coordinates."""
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image

from central_v2.backend.state.catalog import build_catalog
from central_v2.backend.state.manga_state import resolve_manga
from central_v2.backend.state.work_layout import merge_root
from central_v2.backend.orchestration.bubble_sommelier.artifacts import load_review_report
from .auto_cleaner_check_geometry import _mapear_page_name
from .level3_source import mapear_input_image
from .sensitivity_preview import parse_percent
from .stages import LEVEL3, stage_chapter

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
    if payload["origin"] not in {"mapear", "sommelier"}:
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
    else:
        report_path = stage_chapter(manga, "BUBBLE_SOMMELIER", chapter) / "report.json"
        document = load_review_report(manga, chapter,
                                      stage_dir=stage_chapter(manga, "BUBBLE_SOMMELIER", chapter))
        page = next((item for item in document["pages"] if item["page_id"] == source), None)
        item = next((bubble for bubble in page["bubbles"]
                     if bubble["identity"] == payload["candidate"]), None) if page else None
        if item is None:
            raise ValueError("Balão não consta do relatório Sommelier.")
        page_name = source
        analyzed = merge_root(manga) / chapter / source
    original = merge_root(manga) / chapter / page_name
    if (original.suffix.lower() != ".png" or not original.is_file()
            or not original.resolve().is_relative_to(manga)
            or not analyzed.is_file() or not analyzed.resolve().is_relative_to(manga)):
        raise ValueError("Imagem de origem indisponível.")
    if payload["origin"] == "sommelier" and page.get("input_sha256"):
        if sha256(original.read_bytes()).hexdigest() != page["input_sha256"]:
            raise ValueError("PROPOSTA_OBSOLETA: imagem analisada pelo Sommelier mudou.")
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
        box = tuple(raw.get(key) for key in ("x1", "y1", "x2", "y2")) if isinstance(raw, dict) else None
    if (box is None or any(type(v) not in {int, float} for v in box)
            or not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height)):
        raise ValueError("Área mapeada fora da imagem.")
    box = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError("Área mapeada vazia.")
    return {"manga_path": manga, "page": page_name, "original": original,
            "analyzed": analyzed, "box": box, "percent": percent,
            "report_sha256": sha256(report_path.read_bytes()).hexdigest(),
            "source_sha256": sha256(original.read_bytes()).hexdigest()}
