"""Versioned review and explicit publication of a sensitized page."""
import json
from pathlib import Path

from PIL import UnidentifiedImageError

from central_v2.backend.orchestration.textoff_merged.sensitivity_final_review import (
    inspect, review_image,
)
from central_v2.backend.orchestration.textoff_merged.sensitivity_final_apply import apply
from .response import RouteResponse


def _json(payload, status=200):
    return RouteResponse(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def proposal_response(payload: object, output_root: Path) -> RouteResponse:
    try:
        return _json(inspect(payload, output_root))
    except (ValueError, OSError, KeyError, TypeError, UnidentifiedImageError) as error:
        return _json({"error": str(error)}, 409 if "PROPOSTA_OBSOLETA" in str(error) else 400)
    except RuntimeError:
        return _json({"error": "Não foi possível gerar a prévia sensibilizada."}, 500)


def image_response(query: dict, output_root: Path) -> RouteResponse:
    try:
        return RouteResponse(200, review_image(query, output_root), "image/png")
    except (ValueError, OSError, KeyError, TypeError, StopIteration, UnidentifiedImageError):
        return _json({"error": "Prévia indisponível ou obsoleta."}, 404)
    except RuntimeError:
        return _json({"error": "Não foi possível gerar a prévia sensibilizada."}, 500)


def apply_response(payload: object, output_root: Path) -> RouteResponse:
    try:
        return _json(apply(payload, output_root))
    except (ValueError, OSError, KeyError, TypeError, StopIteration, UnidentifiedImageError) as error:
        return _json({"error": str(error)}, 409 if "PROPOSTA_OBSOLETA" in str(error) else 400)
    except RuntimeError:
        return _json({"error": "Não foi possível aplicar a prévia sensibilizada."}, 500)
