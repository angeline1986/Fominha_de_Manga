"""Build an isolated sensitized result limited to one mapped balloon."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image, ImageChops

from .final_consolidated import read_final_page
from .mapped_sensitivity_source import FIELDS, resolve
from .sensitivity_preview import preview_bytes

IMAGE_ROUTE = "/api/textoff/sensitivity/mapped/image"


def images(payload: dict, output_root: Path) -> tuple[dict, bytes, bytes, bytes]:
    source = resolve(payload, output_root)
    try:
        current_row, current_path, manifest_hash = read_final_page(
            source["manga_path"], payload["chapter"], source["page"])
        current_bytes = current_path.read_bytes()
        current_hash = current_row["sha256"]
    except ValueError as error:
        if "indisponível" not in str(error) and "ausente" not in str(error):
            raise
        current_bytes = source["analyzed"].read_bytes()
        current_hash = sha256(current_bytes).hexdigest()
        manifest_hash = None
    if sha256(current_bytes).hexdigest() != current_hash:
        raise ValueError("PROPOSTA_OBSOLETA: imagem final mudou.")
    sensitized = preview_bytes({"before": source["original"], "after": source["original"]},
                               source["percent"], baseline=False)
    with (Image.open(BytesIO(current_bytes)) as current,
          Image.open(BytesIO(sensitized)) as cleaned,
          Image.open(source["original"]) as original):
        if current.size != cleaned.size or original.size != cleaned.size:
            raise ValueError("Dimensões da prévia sensibilizada divergentes.")
        box = source["box"]
        before_crop = current.crop(box).convert("RGBA")
        cleaned_crop = cleaned.crop(box).convert("RGBA")
        original_crop = original.crop(box).convert("RGBA")
        channels = ImageChops.difference(original_crop, cleaned_crop).split()
        mask = channels[0]
        for channel in channels[1:]:
            mask = ImageChops.lighter(mask, channel)
        mask = mask.point(lambda value: 255 if value else 0)
        after_crop = Image.composite(cleaned_crop, before_crop, mask)
        same_pixels = before_crop.tobytes() == after_crop.tobytes()
        candidate = current.convert("RGBA")
        candidate.paste(after_crop, box[:2])
        current_crop = _png(before_crop)
        candidate_crop = _png(after_crop)
        candidate_bytes = _png(candidate)
    binding = {**payload, "report_sha256": source["report_sha256"],
               "source_sha256": source["source_sha256"], "current_sha256": current_hash,
               "manifest_sha256": manifest_hash, "candidate_sha256": sha256(candidate_bytes).hexdigest()}
    version = sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()
    review = {**payload, "page": source["page"], "box": source["box"],
              "percent": source["percent"], "version": version,
              "can_apply": manifest_hash is not None,
              "same_as_current": same_pixels,
              "current_sha256": current_hash, "candidate_sha256": binding["candidate_sha256"],
              "manifest_sha256": manifest_hash,
              "current_image_url": IMAGE_ROUTE + "?" + urlencode({**payload, "version": version, "side": "current"}),
              "candidate_image_url": IMAGE_ROUTE + "?" + urlencode({**payload, "version": version, "side": "candidate"})}
    return review, current_crop, candidate_crop, candidate_bytes


def inspect(payload: dict, output_root: Path) -> dict:
    return images(payload, output_root)[0]


def review_image(query: dict, output_root: Path) -> bytes:
    payload = {field: (query.get(field) or [""])[0] for field in FIELDS}
    side, version = (query.get("side") or [""])[0], (query.get("version") or [""])[0]
    if side not in {"current", "candidate"} or not version:
        raise ValueError("Prévia inválida.")
    review, current, candidate, _ = images(payload, output_root)
    if review["version"] != version:
        raise ValueError("PROPOSTA_OBSOLETA: prévia mudou.")
    return current if side == "current" else candidate


def _png(image: Image.Image) -> bytes:
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()
