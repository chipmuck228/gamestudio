"""Bounded, decoded image validation via Pillow.

The file-size and pixel caps are enforced before a full decode. Decode uses a
version-pinned Pillow dependency; image dimensions come from the decoder, and
the decoder's real format is authoritative for MIME.
"""

from io import BytesIO
from PIL import Image

MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 40_000_000
MIME_FOR_FORMAT = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
}


def verify(data, requested_mime):
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("empty")
    if len(data) > MAX_BYTES:
        raise ValueError("too_large")
    try:
        with Image.open(BytesIO(bytes(data))) as probe:
            width, height = probe.size
            fmt = (probe.format or "").upper()
    except Exception:
        raise ValueError("corrupt")
    if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
        raise ValueError("pixels")
    mime = MIME_FOR_FORMAT.get(fmt)
    if mime is None:
        raise ValueError("mime")
    if mime != requested_mime:
        raise ValueError("mime")
    try:
        with Image.open(BytesIO(bytes(data))) as img:
            img.load()
    except Exception:
        raise ValueError("corrupt")
    return mime, width, height
