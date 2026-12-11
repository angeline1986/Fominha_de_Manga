"""Route dispatch for the independent TextOff Merged flow."""
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from config.data_paths import OUTPUT_ROOT
from central_v2.backend.routes.textoff_comparison import comparison_response
from central_v2.backend.routes.textoff_residue_occurrences import (
    ROUTE as RESIDUE_OCCURRENCES_ROUTE, residue_occurrences_get_response,
    residue_occurrences_post_response,
)
from central_v2.backend.routes.solid_stage import (
    ROUTE as SOLID_ROUTE, overview as solid_overview, execute as solid_execute,
    page_image as solid_image,
)
from central_v2.backend.routes.response import RouteResponse
from central_v2.backend.routes.sensitivity_final import (
    proposal_response as sensitivity_proposal,
    image_response as sensitivity_image,
    apply_response as sensitivity_apply,
)
from central_v2.backend.routes.mapped_sensitivity import (
    proposal_response as mapped_sensitivity_proposal,
    image_response as mapped_sensitivity_image,
    apply_response as mapped_sensitivity_apply,
)
from central_v2.backend.routes.special_page_restore import (
    ROUTE as RESTORE_PAGE_ROUTE, get_response as restore_page_get,
    post_response as restore_page_post,
)
from central_v2.backend.routes.special_treatments import (
    EXECUTE_ROUTE as SPECIAL_TREATMENTS_EXECUTE_ROUTE,
    execute_special_treatments_response,
)
from central_v2.backend.routes.textoff_merged import (
    execute_textoff_merged_level1_response, execute_textoff_merged_level2_response,
    execute_textoff_merged_level3_response, execute_textoff_merged_response,
    execute_textoff_merged_special_response, textoff_merged_level3_image_response,
    textoff_merged_level_response, textoff_merged_response,
)


def dispatch_textoff_merged_get(request, output_root: Path) -> RouteResponse | None:
    if request.path == "/api/textoff/sensitivity/mapped/image":
        return mapped_sensitivity_image(parse_qs(request.query), output_root)
    if request.path == "/api/textoff/sensitivity/final/image":
        return sensitivity_image(parse_qs(request.query), output_root)
    if request.path == "/api/textoff/check/reset-merge/preflight":
        from central_v2.backend.routes.reset_merge_preflight_route import response
        return response(request.query, output_root)
    if request.path == SOLID_ROUTE:
        return solid_overview(parse_qs(request.query), output_root)
    if request.path == SOLID_ROUTE + "/image":
        return solid_image(parse_qs(request.query), output_root)
    if request.path in {RESTORE_PAGE_ROUTE, RESTORE_PAGE_ROUTE + "/image"}:
        return restore_page_get(parse_qs(request.query), output_root,
                                image=request.path.endswith("/image"))
    if request.path == RESIDUE_OCCURRENCES_ROUTE:
        return residue_occurrences_get_response(parse_qs(request.query), output_root)
    if request.path in {"/api/textoff/comparison", "/api/textoff/comparison/image"}:
        return comparison_response(parse_qs(request.query), output_root,
                                   image=request.path.endswith("/image"))
    if request.path == "/api/textoff/merged":
        return textoff_merged_response(parse_qs(request.query), output_root)
    levels = {"level1": "I", "level2": "II", "level3": "III",
              "levelIV": "IV", "levelV": "V"}
    name = request.path.rsplit("/", 1)[-1]
    if name in levels and request.path.startswith("/api/textoff/merged/"):
        return textoff_merged_level_response(levels[name], parse_qs(request.query), output_root)
    if request.path == "/api/textoff/merged/level3/image":
        return textoff_merged_level3_image_response(parse_qs(request.query), output_root)
    return None


def dispatch_textoff_merged_post(path: str, payload: object,
                                 output_root: Path = OUTPUT_ROOT) -> RouteResponse | None:
    route = urlparse(path).path
    if route == "/api/textoff/sensitivity/mapped/proposal":
        return mapped_sensitivity_proposal(payload, output_root)
    if route == "/api/textoff/sensitivity/mapped/apply":
        return mapped_sensitivity_apply(payload, output_root)
    if route == "/api/textoff/sensitivity/final/proposal":
        return sensitivity_proposal(payload, output_root)
    if route == "/api/textoff/sensitivity/final/apply":
        return sensitivity_apply(payload, output_root)
    if route == "/api/textoff/check/reset-merge":
        from central_v2.backend.routes.reset_check_route import post
        return post(payload, output_root)
    if route == SOLID_ROUTE + "/execute":
        return solid_execute(payload, output_root)
    if route == RESTORE_PAGE_ROUTE:
        return restore_page_post(payload, output_root)
    if route == RESIDUE_OCCURRENCES_ROUTE:
        return residue_occurrences_post_response(payload, output_root)
    if route == SPECIAL_TREATMENTS_EXECUTE_ROUTE:
        return execute_special_treatments_response(payload, output_root)
    if route == "/api/textoff/merged/level1/exception":
        from central_v2.backend.routes.textoff_level1_exception import post
        return post(payload, output_root)
    handlers = {
        "/api/textoff/merged/execute": execute_textoff_merged_response,
        "/api/textoff/merged/level1/execute": execute_textoff_merged_level1_response,
        "/api/textoff/merged/level2/execute": execute_textoff_merged_level2_response,
        "/api/textoff/merged/level3/execute": execute_textoff_merged_level3_response,
    }
    handler = handlers.get(route)
    if handler is not None:
        return handler(payload, output_root)
    for level in ("IV", "V"):
        if route == f"/api/textoff/merged/level{level}/execute":
            return execute_textoff_merged_special_response(level, payload, output_root)
    return None
