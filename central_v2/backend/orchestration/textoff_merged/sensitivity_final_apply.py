"""Publish one reviewed sensitivity preview with recoverable final-page history."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import shutil

from central_v2.backend.state.manga_state import resolve_manga
from central_v2.backend.orchestration.textoff_special.artifacts import sha256 as file_sha256
from .comparison import comparison_pairs, pair_version
from .final_consolidated import _payload, read_final_page
from .final_consolidated_manifest import read_manifest, write_manifest
from .laboratorio_final_apply import _copy_verified
from .sensitivity_final_review import FIELDS, inspect
from .sensitivity_preview import preview_bytes
from .special_styled_transaction import begin, discard_staging, publish
from .stages import stage_chapter

ORIGIN = "AUTO_CLEANER_SENSIBILIZADO"


def apply(payload: dict, output_root: Path) -> dict:
    if (not isinstance(payload, dict) or set(payload) not in (
            {*FIELDS, "version", "confirmed"}, {*FIELDS, "mode", "version", "confirmed"})
            or payload.get("confirmed") is not True
            or not isinstance(payload.get("version"), str)):
        raise ValueError("Confirmação e versão da comparação são obrigatórias.")
    identity = {key: payload[key] for key in FIELDS}
    if "mode" in payload:
        identity["mode"] = payload["mode"]
    review = inspect(identity, output_root)
    if review["version"] != payload["version"]:
        raise ValueError("PROPOSTA_OBSOLETA: compare as imagens novamente.")
    if review["same_as_current"]:
        raise ValueError("O resultado escolhido já é a imagem final vigente.")
    manga = resolve_manga(output_root, review["provider"], review["manga"]).resolve()
    target = stage_chapter(manga, "CONSOLIDADO_FINAL", review["chapter"],
                           read_legacy=False).resolve()
    if not target.is_relative_to(manga) or not target.is_dir():
        raise ValueError("Destino do Consolidado Final inválido.")
    transaction_id, folder = begin(manga, review["chapter"])
    try:
        staged = folder / "stages/final"
        archive, snapshot = _prepare(manga, target, staged, review, transaction_id)

        def validate():
            if inspect(identity, output_root)["version"] != review["version"]:
                raise ValueError("PROPOSTA_OBSOLETA: Consolidado Final mudou.")
            _verify(staged, manga, review, archive, snapshot, transaction_id)

        def validate_published():
            _verify(target, manga, review, archive, snapshot, transaction_id)

        publish(manga, folder, [{"target": str(target), "staged": str(staged)}],
                validate, validate_published)
        return {"status": "applied", "chapter": review["chapter"], "page": review["page"],
                "sensitivity": review["sensitivity"], "sha256": review["candidate_sha256"],
                "previous_sha256": review["current_sha256"], "transaction_id": transaction_id}
    finally:
        if folder.exists():
            discard_staging(folder)


def _prepare(manga, target, staged, review, transaction_id):
    shutil.copytree(target, staged, symlinks=True)
    previous = read_manifest(staged / "json/final-manifest.json", manga, review["chapter"])
    page = review["page"]
    old = previous["pages"][page]
    if old["sha256"] != review["current_sha256"]:
        raise ValueError("PROPOSTA_OBSOLETA: página final mudou.")
    if (staged / page).is_symlink():
        raise ValueError("Página final com ligação simbólica não pode ser substituída.")
    archive = Path("history") / old["sha256"] / page
    _copy_verified(staged / page, staged / archive, old["sha256"])
    pair = next(item for item in comparison_pairs(manga, review["chapter"], "1",
                check=review.get("mode") == "check")
                if item["name"] == page)
    if pair_version(pair) != review["comparison_version"]:
        raise ValueError("PROPOSTA_OBSOLETA: Auto-Cleaner mudou.")
    candidate = preview_bytes(pair, review["percent"])
    if sha256(candidate).hexdigest() != review["candidate_sha256"]:
        raise ValueError("PROPOSTA_OBSOLETA: prévia sensibilizada mudou.")
    snapshot = Path("sensibilizado") / transaction_id / page
    (staged / snapshot).parent.mkdir(parents=True, exist_ok=True)
    (staged / snapshot).write_bytes(candidate)
    (staged / page).write_bytes(candidate)
    now = datetime.now(timezone.utc).isoformat()
    history = list(previous.get("history", []))
    history.append({"page": page, "superseded": old, "superseded_at": now,
                    "reason": "sensitivity_apply", "archived_artifact": archive.as_posix(),
                    "archived_sha256": old["sha256"], "transaction_id": transaction_id})
    pages = dict(previous["pages"])
    pages[page] = {"page": page, "artifact": page, "sha256": review["candidate_sha256"],
                   "origin": ORIGIN, "treatment": "sensibilizado",
                   "comparison_mode": review.get("mode", "level1"),
                   "sensitivity_percent": review["percent"],
                   "source_sha256": file_sha256(pair["before"]),
                   "comparison_version": review["comparison_version"],
                   "sensitivity_snapshot": snapshot.as_posix(),
                   "visual_review": "confirmed", "applied_at": now,
                   "transaction_id": transaction_id, "review_version": review["version"]}
    write_manifest(staged, _payload(manga, review["chapter"], pages, history,
                                    previous["source_intermediate_manifest_sha256"]))
    _verify(staged, manga, review, archive, snapshot, transaction_id)
    return archive, snapshot


def _verify(folder, manga, review, archive, snapshot, transaction_id):
    manifest = read_manifest(folder / "json/final-manifest.json", manga, review["chapter"])
    page = review["page"]
    row = manifest["pages"][page]
    events = [item for item in manifest.get("history", []) if isinstance(item, dict)
              and item.get("transaction_id") == transaction_id]
    if (row.get("origin") != ORIGIN or row.get("sha256") != review["candidate_sha256"]
            or row.get("review_version") != review["version"]
            or row.get("comparison_version") != review["comparison_version"]
            or row.get("comparison_mode") != review.get("mode", "level1")
            or row.get("sensitivity_percent") != review["percent"]
            or row.get("visual_review") != "confirmed"
            or row.get("sensitivity_snapshot") != snapshot.as_posix()
            or len(events) != 1 or events[0].get("archived_artifact") != archive.as_posix()
            or file_sha256(folder / archive) != review["current_sha256"]
            or file_sha256(folder / snapshot) != review["candidate_sha256"]):
        raise ValueError("Publicação sensibilizada sem histórico verificável.")
