#!/usr/bin/env python3
"""Copy the pre-built entry.png to the output location and validate it.

The poster image is already built and lives next to this script as
``entry.png``. This program does no rendering and no network access: it
copies the file byte-for-byte, then re-reads the copy and validates it
again before reporting success.

Usage::

    python3 main.py [OUTPUT]

OUTPUT is a file path, or a directory in which case ``entry.png`` is
written inside it. With no argument the output is
``$MAKEFUN_OUTPUT_DIR/entry.png`` when that variable is set, then
``/output/entry.png`` when ``/output`` exists, otherwise ``./entry.png``.

Only the Python standard library is used. The program is deterministic:
the same input always produces the same output and the same report line.
"""

import hashlib
import os
import struct
import sys
import zlib

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MAX_BYTES = 1_048_576
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024

# Channels per pixel for each PNG colour type.
CHANNELS_BY_COLOR_TYPE = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def fail(message):
    """Report a validation failure and exit non-zero."""
    print("error: " + message, file=sys.stderr)
    raise SystemExit(1)


def read_file(path):
    with open(path, "rb") as handle:
        return handle.read()


def expected_raw_size(width, height, bit_depth, color_type):
    """Raw scanline bytes the IHDR header implies for a non-interlaced PNG."""
    channels = CHANNELS_BY_COLOR_TYPE.get(color_type)
    if channels is None:
        fail("unsupported PNG colour type %d" % color_type)
    bits_per_pixel = channels * bit_depth
    row_bytes = (width * bits_per_pixel + 7) // 8 + 1  # +1 filter byte
    return row_bytes * height


def validate_png(data):
    """Check the PNG bytes; fail with a clear error on the first problem."""
    if len(data) < len(PNG_MAGIC) or data[: len(PNG_MAGIC)] != PNG_MAGIC:
        fail("not a PNG file (bad magic bytes)")
    if len(data) > MAX_BYTES:
        fail("file is %d bytes, over the %d byte limit" % (len(data), MAX_BYTES))

    offset = len(PNG_MAGIC)
    width = height = bit_depth = color_type = None
    idat = bytearray()
    seen_first = False
    seen_iend = False
    while offset < len(data):
        if offset + 8 > len(data):
            fail("truncated chunk header")
        (length,) = struct.unpack(">I", data[offset : offset + 4])
        chunk_type = data[offset + 4 : offset + 8]
        body_start = offset + 8
        body_end = body_start + length
        if body_end + 4 > len(data):
            fail("truncated %s chunk" % chunk_type.decode("latin-1"))
        body = data[body_start:body_end]
        (crc_stored,) = struct.unpack(">I", data[body_end : body_end + 4])
        crc_actual = zlib.crc32(chunk_type + body) & 0xFFFFFFFF
        if crc_actual != crc_stored:
            fail("bad CRC in %s chunk" % chunk_type.decode("latin-1"))
        if not seen_first:
            if chunk_type != b"IHDR":
                fail("first chunk is not IHDR")
            seen_first = True
            if length != 13:
                fail("IHDR chunk has wrong length")
            width, height, bit_depth, color_type = struct.unpack(
                ">IIBB", body[:10]
            )
            if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
                fail(
                    "image is %dx%d, expected %dx%d"
                    % (width, height, EXPECTED_WIDTH, EXPECTED_HEIGHT)
                )
            if body[12] != 0:
                fail("interlaced PNG not supported")
        if chunk_type == b"IDAT":
            idat.extend(body)
        if chunk_type == b"IEND":
            if length != 0:
                fail("IEND chunk is not empty")
            if body_end + 4 != len(data):
                fail("trailing bytes after IEND")
            seen_iend = True
            break
        offset = body_end + 4
    if not seen_iend:
        fail("missing IEND chunk")

    expected = expected_raw_size(width, height, bit_depth, color_type)
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        fail("IDAT data does not inflate: %s" % exc)
    if len(raw) != expected:
        fail("inflated IDAT is %d bytes, expected %d" % (len(raw), expected))


def resolve_output():
    """Pick the output path, in the order the spec defines."""
    if len(sys.argv) > 1:
        target = sys.argv[1]
        if os.path.isdir(target):
            return os.path.join(target, "entry.png")
        return target
    env_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if env_dir:
        return os.path.join(env_dir, "entry.png")
    if os.path.isdir("/output"):
        return "/output/entry.png"
    return "entry.png"


def main():
    if len(sys.argv) > 2:
        fail("usage: main.py [OUTPUT]")
    here = os.path.dirname(os.path.abspath(__file__))
    source = os.path.join(here, "entry.png")
    if not os.path.isfile(source):
        fail("source not found: %s" % source)
    data = read_file(source)
    validate_png(data)

    target = resolve_output()
    parent = os.path.dirname(os.path.abspath(target))
    os.makedirs(parent, exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(data)

    copied = read_file(target)
    if copied != data:
        fail("copy mismatch after write")
    validate_png(copied)

    digest = hashlib.sha256(copied).hexdigest()
    print("ok: entry.png %d bytes sha256=%s" % (len(copied), digest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
