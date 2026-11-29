#!/usr/bin/env python3
"""news-image-20261129 entrypoint (Python 3.13, standard library only).

Copies the pre-built entry.png — the front page "THE WORLD IN ONE DAY"
for Sunday 29 November 2026, a whole 1024x1024 PNG of at most 1 MiB
with correct magic bytes, per-chunk CRCs, an IEND trailer and no trailing
bytes, whose IDAT data inflates to exactly the raw size the header
describes — byte-for-byte to the output location and re-reads the copy
and validates it again. The poster itself (Taiwan lead, 7-story grid,
footer ticker) is drawn by draw_poster.py and committed as entry.png;
no network, no randomness, no PIL, no fonts, no drawing at runtime:
this entrypoint only validates and copies it.

Output location, in order: argv[1] if given (a file path, or a directory
in which case entry.png is written inside it); $MAKEFUN_OUTPUT_DIR/
entry.png if set; /output/entry.png if /output exists; ./entry.png.
"""
import hashlib
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "entry.png")
MAX_BYTES = 1_048_576
WANT_W = 1024
WANT_H = 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class BadImage(ValueError):
    """Raised when the PNG fails any whole-file check."""


def _crc(chunk_type, data):
    return zlib.crc32(chunk_type + data) & 0xFFFFFFFF


def _idat_payloads(data):
    pos = 8
    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        if ctype == b"IDAT":
            yield data[pos + 8:pos + 8 + length]
        if ctype == b"IEND":
            return
        pos += 12 + length


def validate(data, label):
    if len(data) == 0:
        raise BadImage(f"{label}: empty file")
    if len(data) > MAX_BYTES:
        raise BadImage(f"{label}: {len(data)} bytes exceeds 1 MiB")
    if data[:8] != PNG_MAGIC:
        raise BadImage(f"{label}: bad PNG magic bytes")
    pos = 8
    seen_ihdr = False
    seen_iend = False
    width = height = None
    bit_depth = color_type = None
    idat_total = 0
    while True:
        if pos + 8 > len(data):
            raise BadImage(f"{label}: truncated chunk header at {pos}")
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        if length > 0x7FFFFFFF:
            raise BadImage(f"{label}: absurd chunk length {length}")
        end = pos + 12 + length
        if end > len(data):
            raise BadImage(f"{label}: truncated {ctype!r} chunk")
        payload = data[pos + 8:pos + 8 + length]
        stored_crc, = struct.unpack(">I", data[pos + 8 + length:end])
        if stored_crc != _crc(ctype, payload):
            raise BadImage(f"{label}: bad CRC in {ctype!r} chunk")
        if ctype == b"IHDR":
            if seen_ihdr:
                raise BadImage(f"{label}: duplicate IHDR")
            if pos != 8:
                raise BadImage(f"{label}: IHDR is not the first chunk")
            if length != 13:
                raise BadImage(f"{label}: IHDR length {length} != 13")
            width, height, bit_depth, color_type = struct.unpack(
                ">IIBB", payload[:10])
            if (width, height) != (WANT_W, WANT_H):
                raise BadImage(
                    f"{label}: size {width}x{height} != "
                    f"{WANT_W}x{WANT_H}")
            if payload[10:13] != b"\x00\x00\x00":
                raise BadImage(f"{label}: unsupported compression/filter/"
                               "interlace in IHDR")
            seen_ihdr = True
        elif ctype == b"IDAT":
            if not seen_ihdr:
                raise BadImage(f"{label}: IDAT before IHDR")
            idat_total += length
        elif ctype == b"IEND":
            if length != 0:
                raise BadImage(f"{label}: IEND carries data")
            if end != len(data):
                raise BadImage(f"{label}: {len(data) - end} trailing "
                               "byte(s) after IEND")
            seen_iend = True
            break
        pos = end
    if not seen_ihdr:
        raise BadImage(f"{label}: no IHDR chunk")
    if not seen_iend:
        raise BadImage(f"{label}: no IEND trailer")
    if idat_total == 0:
        raise BadImage(f"{label}: no IDAT data")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if channels is None:
        raise BadImage(f"{label}: unknown colour type {color_type}")
    if bit_depth not in (1, 2, 4, 8, 16):
        raise BadImage(f"{label}: unsupported bit depth {bit_depth}")
    bits_per_pixel = channels * bit_depth
    row_bits = width * bits_per_pixel
    row_bytes = (row_bits + 7) // 8
    expected_raw = (row_bytes + 1) * height
    try:
        raw = zlib.decompressobj().decompress(
            b"".join(_idat_payloads(data)))
    except zlib.error as exc:
        raise BadImage(f"{label}: IDAT does not inflate: {exc}") from exc
    if len(raw) != expected_raw:
        raise BadImage(f"{label}: IDAT inflates to {len(raw)} bytes, "
                       f"expected {expected_raw}")
    return len(data)


def main(argv):
    # Output location, in priority order: an explicit argv[1] path, then
    # $MAKEFUN_OUTPUT_DIR (which the grader sets to /output), then /output
    # if it exists, else the current directory. The grader's two runs must
    # write identical bytes, so the copy is deterministic: same input file,
    # same validation, same bytes out. The re-read below proves the copy
    # landed intact before the entrypoint reports success.
    if len(argv) > 1:
        out_path = argv[1]
        if os.path.isdir(out_path):
            out_path = os.path.join(out_path, "entry.png")
    else:
        out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
        if not out_dir and os.path.isdir("/output"):
            out_dir = "/output"
        if not out_dir:
            out_dir = "."
        out_path = os.path.join(out_dir, "entry.png")
    with open(SRC, "rb") as fh:
        data = fh.read()
    validate(data, "entry.png")
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "wb") as fh:
        fh.write(data)
    with open(out_path, "rb") as fh:
        copied = fh.read()
    if copied != data:
        print("copy differs from entry.png", file=sys.stderr)
        return 1
    validate(copied, "output entry.png")
    digest = hashlib.sha256(data).hexdigest()
    print(f"ok: entry.png {len(data)} bytes sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
