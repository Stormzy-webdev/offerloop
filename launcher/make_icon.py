"""Draws Offerloop's icon and saves it as launcher/offerloop.ico.

    backend\\.venv\\Scripts\\python launcher\\make_icon.py

The design: an orange rounded square (the app's accent colour) holding a dark
loop that is not quite closed, with a dot finishing it: the "loop" that ends
in an offer. Orange with a dark mark reads well on dark and light desktops.

Standard library only. Each pixel is sampled 4x4 times and averaged, which
gives smooth (anti-aliased) edges. Every size is drawn separately rather than
shrunk from the big one, so the small icons stay crisp. An .ico file is a
small header plus one PNG per size.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ORANGE = (240, 132, 73)  # --accent in the dark theme
DARK = (38, 37, 35)  # --bg in the dark theme
SIZES = (16, 24, 32, 48, 64, 128, 256)
SAMPLES = 4

# Shape, in units where the icon is 1 wide, (0, 0) top-left.
CORNER = 0.22
RING_RADIUS = 0.27
RING_WIDTH = 0.12
GAP_FROM, GAP_TO = 15, 75  # degrees, measured anticlockwise from "east": the gap is top-right
DOT_ANGLE = 45
DOT_RADIUS = 0.085


def in_rounded_square(x: float, y: float) -> bool:
    # Distance to the inner rectangle the corners are rounded around.
    dx = max(abs(x - 0.5) - (0.5 - CORNER), 0)
    dy = max(abs(y - 0.5) - (0.5 - CORNER), 0)
    return dx * dx + dy * dy <= CORNER * CORNER


def in_mark(x: float, y: float) -> bool:
    cx, cy = x - 0.5, 0.5 - y  # y up, so angles go anticlockwise
    distance = math.hypot(cx, cy)
    angle = math.degrees(math.atan2(cy, cx)) % 360
    on_ring = abs(distance - RING_RADIUS) <= RING_WIDTH / 2 and not (GAP_FROM < angle < GAP_TO)
    dot_x = RING_RADIUS * math.cos(math.radians(DOT_ANGLE))
    dot_y = RING_RADIUS * math.sin(math.radians(DOT_ANGLE))
    on_dot = math.hypot(cx - dot_x, cy - dot_y) <= DOT_RADIUS
    return on_ring or on_dot


def draw(size: int) -> bytes:
    """RGBA pixels, row by row, for one size."""
    rows = bytearray()
    step = 1 / (size * SAMPLES)
    for py in range(size):
        rows.append(0)  # PNG filter byte: "none"
        for px in range(size):
            square = mark = 0
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    x = (px * SAMPLES + sx + 0.5) * step
                    y = (py * SAMPLES + sy + 0.5) * step
                    if in_rounded_square(x, y):
                        square += 1
                        mark += in_mark(x, y)
            total = SAMPLES * SAMPLES
            if square == 0:
                rows += b"\0\0\0\0"
                continue
            share = mark / square  # how much of the visible part is the dark mark
            colour = [round(o * (1 - share) + d * share) for o, d in zip(ORANGE, DARK)]
            rows += bytes(colour) + bytes([round(255 * square / total)])
    return bytes(rows)


def png(size: int, pixels: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels, 9)) + chunk(b"IEND", b"")


def ico(images: list[tuple[int, bytes]]) -> bytes:
    """ICONDIR header, one 16-byte entry per image, then the PNGs themselves."""
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, data in images:
        side = size if size < 256 else 0  # 0 means 256 in the .ico format
        out += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return out + b"".join(data for _, data in images)


def main() -> None:
    images = [(size, png(size, draw(size))) for size in SIZES]
    target = Path(__file__).resolve().parent / "offerloop.ico"
    target.write_bytes(ico(images))
    # A PNG copy for the README and the browser tab.
    (target.parent / "offerloop-256.png").write_bytes(images[-1][1])
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
