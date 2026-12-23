"""Image upload validation. Files are decoded in memory and never written to disk."""
from __future__ import annotations

import io
import warnings

from PIL import Image

ALLOWED = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
MAX_PIXELS = 20_000_000


class ImageRejected(ValueError):
    pass


def sanitize(data: bytes, limit: int) -> tuple[bytes, str]:
    """Check type and size by content, then re-encode to drop metadata and trailing payloads."""
    if not data:
        raise ImageRejected("The image file is empty.")
    if len(data) > limit:
        raise ImageRejected(f"The image exceeds the {limit // 1_000_000} MB limit.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            img = Image.open(io.BytesIO(data), formats=list(ALLOWED))
            if img.width * img.height > MAX_PIXELS:
                raise ImageRejected("The image has too many pixels.")
            img.load()
    except ImageRejected:
        raise
    except Exception as exc:  # Pillow raises many types for malformed files
        raise ImageRejected("The file is not a valid PNG, JPEG or WebP image.") from exc
    img = img.convert("RGB")
    img.thumbnail((2000, 2000))
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue(), "image/png"
