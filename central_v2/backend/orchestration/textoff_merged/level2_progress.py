"""Project the Level II worker's per-page files into job progress."""
import json
from pathlib import Path


def _read(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _number(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return 0


def current_progress(progress_file: Path, chapters: list[str]) -> tuple[str, dict] | None:
    total = len(chapters)
    if not total:
        return None
    batch = _read(progress_file)
    if batch.get("status") == "failed":
        return None
    completed = max(0, min(total, _number(batch.get("completed"))))
    if completed < total:
        page_file = Path(f"{progress_file}.{completed + 1}.json")
        page = _read(page_file)
        if page:
            percent = max(0, min(100, _number(page.get("percent"))))
            return chapters[completed], {
                "stage": "level2_page", "percent": min(99, round(
                    100 * (completed + percent / 100) / total)),
                "completed": completed, "total": total,
                "message": f"Cap. {chapters[completed]}: {page.get('detail') or 'Nível II em execução'}",
            }
    if not batch:
        return None
    chapter = chapters[max(0, completed - 1)]
    return chapter, {"stage": "level2", "percent": max(0, min(99, _number(batch.get("percent")))),
                     "completed": completed, "total": total,
                     "message": batch.get("detail") or "Nível II em execução"}
