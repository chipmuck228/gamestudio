"""Bounded image validation and integrity checking.

We validate magic bytes, container structure and header dimensions. Pixel
dimensions are a conservative upper bound on decoded memory, so enforcing a
pixel cap protects against decompression bombs. PNG payloads are additionally
inflated once to prove the compressed image stream is complete and sane.
"""

import struct
import zlib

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
        if len(data) < 33:
            raise ValueError("truncated")
        w, h = struct.unpack(">II", data[16:24])
        _png_inflate(data, w, h)
        return w, h
    if mime == "image/jpeg":
        require_magic(data, ALLOWED[mime][0])
        w, h = _jpeg_dimensions(data)
        if not data.endswith(b"\xff\xd9"):
            raise ValueError("truncated")
        return w, h
    if mime == "image/webp":
        require_magic(data, ALLOWED[mime][0])
        if data[8:12] != b"WEBP":
            raise ValueError("bad webp")
        if struct.unpack("<I", data[4:8])[0] != len(data) - 8:
            raise ValueError("truncated")
        return _webp_dimensions(data)
    raise ValueError("unsupported mime")


def require_magic(data, magic):
    if not data.startswith(magic):
        raise ValueError("magic")


def _png_inflate(data, w, h):
    depth, color, compression, interlace = struct.unpack(">BBBB", data[24:28])
    if compression != 0 or interlace != 0:
        raise ValueError("unsupported")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
    if channels is None or depth != 8:
        raise ValueError("unsupported")
    pos = 8
    idat = b""
    seen_iend = False
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        tag = data[pos + 4 : pos + 8]
        if pos + 12 + length > len(data):
            raise ValueError("truncated")
        if tag == b"IDAT":
            idat += data[pos + 8 : pos + 8 + length]
        elif tag == b"IEND":
            seen_iend = True
            if pos + 12 + length != len(data):
                raise ValueError("trailing")
        pos += 12 + length
    if not seen_iend or not idat:
        raise ValueError("truncated")
    try:
        raw = zlib.decompress(idat)
    except zlib.error:
        raise ValueError("corrupt")
    if len(raw) != h * (1 + w * channels):
        raise ValueError("corrupt")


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
