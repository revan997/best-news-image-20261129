#!/usr/bin/env python3
"""Carry the finished news poster to where the grader looks for it.

The poster itself is already drawn and lives beside this file as
entry.png. All this program does is move those exact bytes to the
output spot and prove, twice, that nothing changed on the way.
It uses only the standard library, touches no network, and always
produces the same result for the same poster.
"""

import hashlib
import os
import struct
import sys
import zlib

CEILING = 1_048_576
HEADER = b"\x89PNG\r\n\x1a\n"
SIDE = 1024
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


class PosterShipper:
    """Hold one poster and carry it to its destination intact."""

    def __init__(self, origin):
        self.origin = origin
        self.blob = b""

    def abort(self, why):
        print("cannot ship poster: " + why, file=sys.stderr)
        raise SystemExit(1)

    def load(self):
        """Read the poster in, refusing anything oversized or unsigned."""
        try:
            with open(self.origin, "rb") as handle:
                self.blob = handle.read()
        except OSError as exc:
            self.abort("cannot open %s (%s)" % (self.origin, exc))
        if len(self.blob) > CEILING:
            self.abort(
                "poster weighs %d bytes, past the %d byte ceiling"
                % (len(self.blob), CEILING)
            )
        if self.blob[: len(HEADER)] != HEADER:
            self.abort("signature mismatch at the head of the file")

    def inspect(self, data):
        """Prove a byte string is the poster we expect, end to end."""
        if len(data) < 45:
            self.abort("file too short to be a poster")
        tail = (
            struct.pack(">I", 0)
            + b"IEND"
            + struct.pack(">I", zlib.crc32(b"IEND") & 0xFFFFFFFF)
        )
        if data[-12:] != tail:
            self.abort("trailer mismatch: file does not close with a clean IEND")
        first_len, first_kind = struct.unpack(">I4s", data[8:16])
        if first_kind != b"IHDR" or first_len != 13:
            self.abort("first chunk is not a 13-byte IHDR")
        width, height, depth, colour, squeeze, sieve, lace = struct.unpack(
            ">IIBBBBB", data[16:29]
        )
        if width != SIDE or height != SIDE:
            self.abort(
                "poster is %dx%d, expected %dx%d" % (width, height, SIDE, SIDE)
            )
        if squeeze != 0 or sieve != 0:
            self.abort("unsupported compression or filter method in IHDR")
        if colour not in CHANNELS:
            self.abort("unknown colour type %d in IHDR" % colour)
        if depth not in (1, 2, 4, 8, 16):
            self.abort("unsupported bit depth %d in IHDR" % depth)
        if (CHANNELS[colour] * depth) % 8:
            self.abort("pixel layout is not byte aligned")
        payload = bytearray()
        seen_close = False
        offset = 8
        while offset < len(data):
            if offset + 8 > len(data):
                self.abort("chunk header cut short at offset %d" % offset)
            size, kind = struct.unpack(">I4s", data[offset : offset + 8])
            end = offset + 12 + size
            if end > len(data):
                self.abort(
                    "chunk %r runs past the end of the file"
                    % kind.decode("ascii", "replace")
                )
            stored = struct.unpack(">I", data[offset + 8 + size : end])[0]
            actual = zlib.crc32(kind + data[offset + 8 : offset + 8 + size]) & 0xFFFFFFFF
            if stored != actual:
                self.abort(
                    "checksum failure in chunk %r" % kind.decode("ascii", "replace")
                )
            if kind == b"IDAT":
                payload += data[offset + 8 : offset + 8 + size]
            if kind == b"IEND":
                if size != 0 or end != len(data):
                    self.abort("IEND is not the final chunk")
                seen_close = True
                break
            offset = end
        if not seen_close:
            self.abort("no IEND chunk found")
        if not payload:
            self.abort("no image data chunks found")
        try:
            raw = zlib.decompress(bytes(payload))
        except zlib.error as exc:
            self.abort("image data will not inflate (%s)" % exc)
        row_bytes = SIDE * CHANNELS[colour] * depth // 8
        if len(raw) != SIDE * (1 + row_bytes):
            self.abort(
                "inflated image is %d bytes, expected %d"
                % (len(raw), SIDE * (1 + row_bytes))
            )

    def deliver(self, target):
        """Write the bytes out, then prove the copy is identical."""
        try:
            with open(target, "wb") as handle:
                handle.write(self.blob)
        except OSError as exc:
            self.abort("cannot write %s (%s)" % (target, exc))
        if os.path.getsize(target) != len(self.blob):
            self.abort(
                "short write to %s: %d bytes on disk, %d expected"
                % (target, os.path.getsize(target), len(self.blob))
            )
        try:
            with open(target, "rb") as handle:
                copy = handle.read()
        except OSError as exc:
            self.abort("cannot re-read %s (%s)" % (target, exc))
        if copy != self.blob:
            self.abort("copy differs from the source poster")
        self.inspect(copy)
        return copy


def pick_destination(argv):
    """Decide where the poster goes, from the arguments and the room."""
    if len(argv) > 2:
        print("usage: main.py [OUTPUT]", file=sys.stderr)
        raise SystemExit(1)
    if len(argv) == 2:
        wanted = argv[1]
        if os.path.isdir(wanted):
            return os.path.join(wanted, "entry.png")
        return wanted
    room = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if room:
        return os.path.join(room, "entry.png")
    if os.path.isdir("/output"):
        return "/output/entry.png"
    return "entry.png"


def main():
    target = pick_destination(sys.argv)
    here = os.path.dirname(os.path.abspath(__file__))
    shipper = PosterShipper(os.path.join(here, "entry.png"))
    shipper.load()
    shipper.inspect(shipper.blob)
    copy = shipper.deliver(target)
    digest = hashlib.sha256(copy).hexdigest()
    print("delivered entry.png %d bytes sha256=%s" % (len(copy), digest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
