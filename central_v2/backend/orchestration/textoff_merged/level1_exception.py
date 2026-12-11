"""Opt-in recovery for one Level I page whose transparent masks diverged."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import tempfile
import time

import cv2
import numpy as np

from processamento.unificacao_imagens import image_stitcher as v3
from central_v2.backend.operational_log import emit
from central_v2.backend.state.work_layout import images_root
from central_v2.backend.orchestration.textoff_special.artifacts import sha256
from .artifact_migration import mirror_stage_chapter
from .artifact_paths import artifact_ref
from .consolidated import rebuild_consolidated
from .execution import _CleanerProgress, validate_selection
from .final_consolidated import rebuild_final_baseline
from .level1_cleaner import _level2_not_run, _manifest, _promote, _result, clean_level1_chapter
from .level1_isolated_destination import isolated_level1_target
from .special_styled_transaction import transaction_lock
from .stages import LEVEL1, stage_chapter
from .write_destination import planned_write_chapter


def execute_level1_exception(manga: Path, chapter: str, page: str, progress,
                             *, origin_job: str, preflight=None) -> list[dict]:
    """Process other MERGEs normally; retain the exceptional page byte-for-byte."""
    validate_selection(manga, [chapter])
    if preflight:
        preflight()
    source_dir = v3.merge_output_dir(images_root(manga) / chapter)
    images = v3.merge_artifact_files(source_dir)
    matches = [image for image in images if image.name == page]
    if len(matches) != 1 or len(images) < 2:
        raise ValueError("A página da exceção não pertence a um capítulo com outras páginas.")
    skipped = matches[0]
    remaining = [image for image in images if image != skipped]
    target = _destination(manga, chapter)
    target.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    progress(chapter, {"stage": "clean", "percent": 0, "completed": 0, "total": 1,
                       "message": f"Cap. {chapter}: preservando {page}; processando as demais páginas."})
    with tempfile.TemporaryDirectory(prefix=f".{target.name}.exception-", dir=target.parent) as folder:
        staged = Path(folder) / "stage"
        clean_level1_chapter(remaining, staged, source_stage="MERGE",
                             progress_job=_CleanerProgress(progress, chapter, 1, 1),
                             chapter_name=chapter)
        report, clean_files, mask_files = _add_skipped_page(
            images, skipped, staged, origin_job, started,
        )
        if preflight:
            preflight()
        _promote(staged, target)
    if isolated_level1_target(manga, chapter) is None and os.environ.get("CENTRAL_V2_LEVEL1_NUMBERED") != "1":
        mirror_stage_chapter(manga, "auto_cleaner", chapter)
    result = _result(images, clean_files, mask_files, report, target)
    result["exceptions"] = [page]
    emit("WARNING", "página preservada por exceção no Nível I", **{
        "capítulo": chapter, "página": page, "job_origem": origin_job,
        "páginas_processadas": len(remaining),
    })
    try:
        result["consolidated"] = rebuild_consolidated(manga, chapter)
        with transaction_lock(manga):
            result["consolidated_final"] = rebuild_final_baseline(manga, chapter)
    except Exception as exc:
        result.update(status="failed", error=f"Nível I publicado, mas a consolidação falhou: {exc}")
    progress(chapter, {"stage": "done", "percent": 100, "completed": 1, "total": 1,
                       "message": f"Cap. {chapter}: {page} preservada; demais páginas concluídas."})
    return [{"chapter": chapter, **result}]


def _destination(manga: Path, chapter: str) -> Path:
    isolated = isolated_level1_target(manga, chapter)
    if isolated is not None:
        return isolated
    if os.environ.get("CENTRAL_V2_LEVEL1_NUMBERED") != "1":
        return planned_write_chapter(manga, "auto_cleaner", chapter)
    return stage_chapter(manga, LEVEL1, chapter, read_legacy=False)


def _add_skipped_page(images, skipped: Path, staged: Path, origin_job: str, started: float):
    report_path = staged / "json/level1-balloon-report.json"
    previous_manifest = json.loads((staged / "json/clean-manifest.json").read_text(encoding="utf-8"))
    previous_sources = previous_manifest.get("source_artifacts")
    if previous_sources != [image.name for image in images if image != skipped]:
        raise RuntimeError("A lista de saídas do Nível I não corresponde às páginas processadas.")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    processed = {item["source"]: item for item in report["pages"]}
    if set(processed) != {image.name for image in images if image != skipped}:
        raise RuntimeError("O Nível I não concluiu todas as outras páginas; exceção cancelada.")
    source_hash = sha256(skipped)
    original = cv2.imread(str(skipped), cv2.IMREAD_UNCHANGED)
    if original is None:
        raise RuntimeError(f"Não foi possível validar {skipped.name}; exceção cancelada.")
    shape = original.shape[:2]
    clean_name = f"{skipped.stem}_clean{skipped.suffix}"
    mask_name = f"{skipped.stem}_mask.png"
    transparent_name = f"{skipped.stem}_transparent_balloons.png"
    clean_copy = staged / artifact_ref("clean", clean_name)
    shutil.copy2(skipped, clean_copy)
    if sha256(skipped) != source_hash or sha256(clean_copy) != source_hash:
        raise RuntimeError("A cópia da página preservada difere do MERGE oficial.")
    for name, pixels in ((mask_name, np.zeros(shape, dtype=np.uint8)),
                         (transparent_name, np.zeros(shape, dtype=np.uint16))):
        if not cv2.imwrite(str(staged / artifact_ref("mask", name)), pixels):
            raise RuntimeError(f"Não foi possível gerar máscara vazia para {skipped.name}.")
    exception = {"page": skipped.name, "reason": "transparent_mask_mismatch",
                 "origin_job": origin_job, "source_sha256": source_hash,
                 "processing_status": "skipped_by_user_exception"}
    processed[skipped.name] = {
        "source": skipped.name, "processing_status": "skipped_by_user_exception",
        "balloons_detected": None, "cleaner_mask_pixels": 0,
        "authorized_mask_pixels": 0, "authorized_percent": 0,
        "components_total": 0, "components_authorized": 0,
        "component_decisions": [], "transparent_balloons": [],
        "transparent_components_deferred": 0, "protected_mask_pixels": 0,
        "transparent_mask_artifact": artifact_ref("mask", transparent_name),
        "deferred_text_mask_artifact": None, "deferred_text_mask_pixels": 0,
        "exception": exception,
    }
    report["pages"] = [processed[image.name] for image in images]
    report["pages_total"] = len(images)
    report["pages_analyzed"] = len(images) - 1
    report["exceptions"] = [exception]
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (staged / "json/level2-report.json").write_text(
        json.dumps(_level2_not_run(len(images)), indent=2, ensure_ascii=False), encoding="utf-8",
    )
    clean_by_source = dict(zip(previous_sources, previous_manifest["clean_artifacts"], strict=True))
    mask_by_source = dict(zip(previous_sources, previous_manifest["mask_artifacts"], strict=True))
    clean_by_source[skipped.name] = artifact_ref("clean", clean_name)
    mask_by_source[skipped.name] = artifact_ref("mask", mask_name)
    clean_files = [staged / clean_by_source[image.name] for image in images]
    mask_files = [staged / mask_by_source[image.name] for image in images]
    if any(not path.is_file() for path in [*clean_files, *mask_files]):
        raise RuntimeError("O Nível I não gerou todos os artefatos; exceção cancelada.")
    manifest = _manifest(images, clean_files, mask_files, "MERGE", report)
    manifest["exceptions"] = [exception]
    manifest["execution"] = {"duration_seconds": round(time.perf_counter() - started, 3),
                             "duration_scope": "chapter_total_with_one_preserved_page"}
    (staged / "json/clean-manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8",
    )
    return report, clean_files, mask_files
