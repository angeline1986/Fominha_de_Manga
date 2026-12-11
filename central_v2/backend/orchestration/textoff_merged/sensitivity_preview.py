"""Render an isolated Level I sensitivity preview for one source page."""
from functools import lru_cache
from decimal import Decimal, InvalidOperation
from pathlib import Path
import tempfile

from .cleaner_process import run_balloon_authorization, run_panel_cleaner


def parse_percent(value) -> float:
    try:
        percent = Decimal(value)
    except (InvalidOperation, TypeError):
        raise ValueError("Sensibilidade inválida.") from None
    if (not percent.is_finite() or percent < Decimal("0.5") or percent > Decimal("20")
            or percent * 2 != int(percent * 2)):
        raise ValueError("Sensibilidade fora do intervalo permitido.")
    return float(percent)


def preview_bytes(pair: dict, percent: float, *, baseline: bool = True) -> bytes:
    """The official output is read only; all candidate artifacts stay temporary."""
    if percent == 1 and baseline:
        return pair["after"].read_bytes()
    source = pair["before"]
    stat = source.stat()
    return _preview_cached(str(source), stat.st_size, stat.st_mtime_ns, percent)


@lru_cache(maxsize=6)
def _preview_cached(source_name: str, size: int, modified_ns: int, percent: float) -> bytes:
    source = Path(source_name)
    clean_bytes, mask_bytes = _raw_candidate(source_name, size, modified_ns)
    with tempfile.TemporaryDirectory(prefix="textoff-sensitivity-") as folder:
        work = Path(folder)
        output = work / "output"
        output.mkdir()
        clean = output / f"{source.stem}_clean.png"
        mask = output / f"{source.stem}_mask.png"
        clean.write_bytes(clean_bytes)
        mask.write_bytes(mask_bytes)
        run_balloon_authorization(
            [source], output, [mask], work / "report.json", work,
            secondary_ratio_threshold=percent / 100, preview_only=True,
        )
        return clean.read_bytes()


@lru_cache(maxsize=3)
def _raw_candidate(source_name: str, size: int, modified_ns: int) -> tuple[bytes, bytes]:
    source = Path(source_name)
    current = source.stat()
    if current.st_size != size or current.st_mtime_ns != modified_ns:
        raise ValueError("Imagem original alterada durante a prévia.")
    with tempfile.TemporaryDirectory(prefix="textoff-sensitivity-raw-") as folder:
        _, _, cleans, masks = run_panel_cleaner([source], Path(folder))
        return cleans[0].read_bytes(), masks[0].read_bytes()
