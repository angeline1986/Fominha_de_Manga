"""Publish one reviewed balloon crop into the final page with history."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import shutil

from central_v2.backend.orchestration.textoff_special.artifacts import sha256 as file_sha256
from .final_consolidated import _payload
from .final_consolidated_manifest import read_manifest, write_manifest
from .laboratorio_final_apply import _copy_verified
from .mapped_sensitivity_review import images
from .mapped_sensitivity_source import FIELDS
from .special_styled_transaction import begin, discard_staging, publish
from .stages import stage_chapter

ORIGIN = "AUTO_CLEANER_SENSIBILIZADO"


def apply(payload: dict, output_root: Path) -> dict:
    if (not isinstance(payload, dict) or set(payload) != {*FIELDS, "version", "confirmed"}
            or payload.get("confirmed") is not True or not isinstance(payload.get("version"), str)):
        raise ValueError("Confirmação e versão da seleção são obrigatórias.")
    identity = {field: payload[field] for field in FIELDS}
    review, _current_crop, _candidate_crop, candidate = images(identity, output_root)
    if review["version"] != payload["version"]:
        raise ValueError("PROPOSTA_OBSOLETA: selecione o balão novamente.")
    if not review["can_apply"]:
        raise ValueError("Consolidado Final indisponível para esta página.")
    if review["same_as_current"]:
        raise ValueError("O balão sensibilizado já corresponde à página final.")
    manga = Path(output_root) / review["provider"] / review["manga"]
    manga = manga.resolve()
    target = stage_chapter(manga, "CONSOLIDADO_FINAL", review["chapter"],
                           read_legacy=False).resolve()
    if not target.is_relative_to(manga) or not target.is_dir():
        raise ValueError("Destino do Consolidado Final inválido.")
    transaction_id, folder = begin(manga, review["chapter"])
    try:
        staged = folder / "stages/final"
        shutil.copytree(target, staged, symlinks=True)
        page = review["page"]
        previous = read_manifest(staged / "json/final-manifest.json", manga, review["chapter"])
        old = previous["pages"].get(page)
        if not old or old["sha256"] != review["current_sha256"] or (staged / page).is_symlink():
            raise ValueError("PROPOSTA_OBSOLETA: página final mudou.")
        archive = Path("history") / old["sha256"] / page
        _copy_verified(staged / page, staged / archive, old["sha256"])
        snapshot = Path("sensibilizado") / transaction_id / page
        (staged / snapshot).parent.mkdir(parents=True, exist_ok=True)
        (staged / snapshot).write_bytes(candidate)
        (staged / page).write_bytes(candidate)
        now = datetime.now(timezone.utc).isoformat()
        history = list(previous.get("history", []))
        history.append({"page": page, "superseded": old, "superseded_at": now,
                        "reason": "mapped_sensitivity_apply", "archived_artifact": archive.as_posix(),
                        "archived_sha256": old["sha256"], "transaction_id": transaction_id})
        pages = dict(previous["pages"])
        pages[page] = {"page": page, "artifact": page, "sha256": review["candidate_sha256"],
                       "origin": ORIGIN, "treatment": "sensibilizado",
                       "sensitivity_percent": review["percent"],
                       "mapped_origin": review["origin"], "mapped_candidate": review["candidate"],
                       "mapped_box": list(review["box"]), "source_sha256": review["current_sha256"],
                       "sensitivity_snapshot": snapshot.as_posix(), "visual_review": "confirmed",
                       "applied_at": now, "transaction_id": transaction_id,
                       "review_version": review["version"]}
        write_manifest(staged, _payload(manga, review["chapter"], pages, history,
                                        previous["source_intermediate_manifest_sha256"]))

        def verify(folder_path):
            manifest = read_manifest(folder_path / "json/final-manifest.json", manga, review["chapter"])
            row = manifest["pages"][page]
            if (row["sha256"] != review["candidate_sha256"]
                    or row["review_version"] != review["version"]
                    or file_sha256(folder_path / archive) != review["current_sha256"]
                    or file_sha256(folder_path / snapshot) != review["candidate_sha256"]):
                raise ValueError("Publicação sensibilizada sem histórico verificável.")

        def validate():
            if images(identity, output_root)[0]["version"] != review["version"]:
                raise ValueError("PROPOSTA_OBSOLETA: origem ou página final mudou.")
            verify(staged)

        publish(manga, folder, [{"target": str(target), "staged": str(staged)}],
                validate, lambda: verify(target))
        return {"status": "applied", "page": page, "candidate": review["candidate"],
                "sha256": sha256(candidate).hexdigest(), "transaction_id": transaction_id}
    finally:
        if folder.exists():
            discard_staging(folder)
