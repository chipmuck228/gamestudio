"""Minimal image sniffing without a decode dependency.

We validate magic bytes, MIME and header dimensions. Pixel dimensions are a
conservative upper bound on decoded memory, so enforcing a pixel cap protects
against decompression bombs without ever decoding the image.
"""

import struct

MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 40_000_000
ALLOWED = {
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
    "image/webp": (b"RIFF", ".webp"),
}


def dimensions(data, mime):
    if mime == "image/png":
        require_magic(data, ALLOWED[mime][0])
        return struct.unpack(">II", data[16:24])
    if mime == "image/jpeg":
        require_magic(data, ALLOWED[mime][0])
        return _jpeg_dimensions(data)
    if mime == "image/webp":
        require_magic(data, ALLOWED[mime][0])
        if data[8:12] != b"WEBP":
            raise ValueError("bad webp")
        return _webp_dimensions(data)
    raise ValueError("unsupported mime")


def require_magic(data, magic):
    if not data.startswith(magic):
        raise ValueError("magic")


def _jpeg_dimensions(data):
    i = 2
    n = len(data)
    while i + 9 < n:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        size = struct.unpack(">H", data[i + 2 : i + 4])[0]
        if marker >= 0xC0 and marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return w, h
        i += 2 + size
    raise ValueError("jpeg dims")


def _webp_dimensions(data):
    chunk = data[12:16]
    if chunk == b"VP8 ":
        return struct.unpack("<HH", data[26:30])
    if chunk == b"VP8L":
        b = data[21:25]
        w = 1 + (b[1] | ((b[2] & 0x3F) << 8))
        h = 1 + ((b[2] >> 6) | (b[3] << 2) | ((b[0] & 0x3F) << 10))
        return w, h
    if chunk == b"VP8X":
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    raise ValueError("webp dims")


def sniff(data, mime):
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("empty")
    if len(data) > MAX_BYTES:
        raise ValueError("too_large")
    if mime not in ALLOWED:
        raise ValueError("mime")
    w, h = dimensions(bytes(data), mime)
    if w <= 0 or h <= 0 or w * h > MAX_PIXELS:
        raise ValueError("pixels")
    return w, h
