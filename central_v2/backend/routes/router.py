"""Keep initial HTTP routes available before importing processing features."""

from pathlib import Path
from urllib.parse import urlparse

from config.data_paths import OUTPUT_ROOT
from central_v2.backend.routes.catalog import catalog_response
from central_v2.backend.routes.health import health_response
from central_v2.backend.routes.response import RouteResponse
from central_v2.backend.routes.static import static_response


def dispatch_get(path: str, output_root: Path = OUTPUT_ROOT) -> RouteResponse | None:
    route = urlparse(path).path
    if route == "/health":
        return RouteResponse(200, health_response())
    if route == "/api/catalog":
        return RouteResponse(200, catalog_response(output_root))
    if not route.startswith("/api/"):
        asset = static_response(route)
        return (RouteResponse(200, asset.body, asset.content_type)
                if asset is not None else None)

    from central_v2.backend.routes.get_dispatch import dispatch_get as dispatch_feature_get
    return dispatch_feature_get(path, output_root)


def dispatch_post(path: str, payload: object,
                  output_root: Path = OUTPUT_ROOT) -> RouteResponse | None:
    from central_v2.backend.routes.post_dispatch import dispatch_post as dispatch_feature_post
    return dispatch_feature_post(path, payload, output_root)
