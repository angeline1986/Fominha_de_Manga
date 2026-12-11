"""Review and apply sensitivity within a persisted mapped balloon."""
import json
from pathlib import Path

from PIL import UnidentifiedImageError

from central_v2.backend.orchestration.textoff_merged.mapped_sensitivity_apply import apply
from central_v2.backend.orchestration.textoff_merged.mapped_sensitivity_review import inspect, review_image
from .response import RouteResponse


def _json(value, status=200):
    return RouteResponse(status, json.dumps(value, ensure_ascii=False).encode("utf-8"))


def proposal_response(payload, output_root: Path):
    try:
        return _json(inspect(payload, output_root))
    except (ValueError, OSError, KeyError, TypeError, IndexError, UnidentifiedImageError) as error:
        return _json({"error": str(error)}, 409 if "PROPOSTA_OBSOLETA" in str(error) else 400)
    except RuntimeError:
        return _json({"error": "Não foi possível sensibilizar o balão."}, 500)


def image_response(query, output_root: Path):
    try:
        return RouteResponse(200, review_image(query, output_root), "image/png")
    except (ValueError, OSError, KeyError, TypeError, IndexError, UnidentifiedImageError):
        return _json({"error": "Prévia indisponível ou obsoleta."}, 404)
    except RuntimeError:
        return _json({"error": "Não foi possível sensibilizar o balão."}, 500)


def apply_response(payload, output_root: Path):
    try:
        return _json(apply(payload, output_root))
    except (ValueError, OSError, KeyError, TypeError, IndexError, UnidentifiedImageError) as error:
        return _json({"error": str(error)}, 409 if "PROPOSTA_OBSOLETA" in str(error) else 400)
    except RuntimeError:
        return _json({"error": "Não foi possível aplicar o balão sensibilizado."}, 500)
