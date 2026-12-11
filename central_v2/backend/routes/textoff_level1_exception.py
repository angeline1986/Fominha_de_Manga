"""Explicit recovery request for one failed transparent-mask page."""
import json
import re
from pathlib import Path

from central_v2.backend.jobs.manager import get_job, submit
from central_v2.backend.orchestration.textoff_merged.level1_exception import execute_level1_exception
from central_v2.backend.routes.response import RouteResponse
from central_v2.backend.routes.textoff_merged import _context, _ensure_v2_session
from central_v2.backend.state.manga_state import resolve_manga
from orquestracao.central_session import legacy_server_active

ROUTE = "/api/textoff/merged/level1/exception"
_DIVERGENCE = re.compile(
    r"Detecção transparente divergente em ([^/\\:\s]+\.png): "
    r"relatório=(\d+) balões, máscaras=(\d+);"
)


def candidate(job: dict | None) -> tuple[str, str] | None:
    if not isinstance(job, dict) or job.get("status") != "failed":
        return None
    failures = [item for item in job.get("results", [])
                if isinstance(item, dict) and item.get("status") == "failed"]
    if len(failures) != 1:
        return None
    item = failures[0]
    chapter, error = item.get("chapter"), item.get("error")
    if not isinstance(chapter, str) or not isinstance(error, str):
        return None
    matches = _DIVERGENCE.findall(error)
    if len(matches) != 1 or "Nível I cancelado" not in error:
        return None
    page, reported, masks = matches[0]
    if int(reported) <= int(masks):
        return None
    return chapter, page


def post(payload: object, output_root: Path) -> RouteResponse:
    try:
        if not isinstance(payload, dict):
            raise ValueError("Solicitação de exceção inválida.")
        provider, name = _context(payload, output_root)
        job_id = payload.get("failed_job")
        if not isinstance(job_id, str):
            raise ValueError("Informe a execução que falhou.")
        failed_job = get_job(job_id)
        selected = candidate(failed_job)
        if selected is None:
            raise ValueError("A execução não contém uma divergência de máscaras elegível.")
        if failed_job.get("context") != {"provider": provider, "manga": name}:
            raise ValueError("A execução que falhou pertence a outra obra.")
        if legacy_server_active():
            raise ValueError("Feche a Central V1 antes de executar TextOff na V2.")
        manga = resolve_manga(output_root, provider, name)
        chapter, page = selected

        def operation(progress, _job_id):
            _ensure_v2_session()
            return execute_level1_exception(manga, chapter, page, progress,
                                            origin_job=job_id, preflight=_ensure_v2_session)

        return RouteResponse(202, _json({"job": submit(operation, total=1, component="CLEANER-I",
                                                 context={"provider": provider, "manga": name}),
                                         "chapter": chapter, "page": page}))
    except ValueError as exc:
        return RouteResponse(400, _json({"error": str(exc)}))
    except OSError:
        return RouteResponse(500, _json({"error": "Não foi possível iniciar a exceção do Nível I."}))


def _json(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
