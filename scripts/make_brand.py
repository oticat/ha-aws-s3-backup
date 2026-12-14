#!/usr/bin/env python3
"""Generate the brand assets HACS expects (`brand/icon.png` and `icon@2x.png`).

Pure standard library: no Pillow on the build machine, and the shape is simple
enough to rasterise by hand with 4x supersampling.

    scripts/make_brand.py
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "custom_components" / "aws_s3_role" / "brand"

BLUE = (3, 169, 244)
WHITE = (255, 255, 255)
SUPERSAMPLE = 4


def rounded_rect(x: float, y: float, size: float, radius: float) -> bool:
    """Return whether a point is inside a rounded square of `size`."""
    cx = min(max(x, radius), size - radius)
    cy = min(max(y, radius), size - radius)
    if radius <= x <= size - radius or radius <= y <= size - radius:
        return True
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2


def bucket(x: float, y: float, size: float) -> bool:
    """Return whether a point is inside the bucket body or its rim."""
    top, bottom = 0.375 * size, 0.800 * size
    if y < top:
        return False
    # Rim: an ellipse on the top edge, a touch wider than the body.
    if (x - 0.5 * size) ** 2 / (0.315 * size) ** 2 + (y - top) ** 2 / (0.065 * size) ** 2 <= 1:
        return True
    if y > bottom:
        return False
    # Body: a trapezoid narrowing towards the bottom.
    t = (y - top) / (bottom - top)
    half_width = (0.290 - 0.075 * t) * size
    return abs(x - 0.5 * size) <= half_width


def arrow(x: float, y: float, size: float) -> bool:
    """Return whether a point is inside the up arrow cut out of the bucket."""
    cx, half = 0.5 * size, abs(x - 0.5 * size)
    # Triangular head.
    if 0.455 * size <= y <= 0.565 * size:
        return half <= (y - 0.455 * size) / (0.110 * size) * 0.115 * size
    # Stem.
    if 0.565 * size <= y <= 0.700 * size:
        return half <= 0.042 * size
    return False


def pixel(x: int, y: int, size: int) -> tuple[int, int, int, int]:
    """Colour of one output pixel, averaging SUPERSAMPLE^2 samples."""
    inside_bg = inside_bucket = inside_arrow = 0
    for sy in range(SUPERSAMPLE):
        for sx in range(SUPERSAMPLE):
            px = x + (sx + 0.5) / SUPERSAMPLE
            py = y + (sy + 0.5) / SUPERSAMPLE
            if not rounded_rect(px, py, size, 0.22 * size):
                continue
            inside_bg += 1
            if bucket(px, py, size):
                inside_bucket += 1
                if arrow(px, py, size):
                    inside_arrow += 1
    total = SUPERSAMPLE**2
    alpha = inside_bg / total
    if alpha == 0:
        return (0, 0, 0, 0)
    # Compose white bucket (minus arrow) over the blue background, on the
    # fraction of samples that are actually inside the rounded square.
    background = inside_bg - inside_bucket + inside_arrow
    channels = []
    for index in range(3):
        value = (BLUE[index] * background + WHITE[index] * (inside_bucket - inside_arrow)) / inside_bg
        channels.append(round(value))
    return (*channels, round(alpha * 255))


def write_png(path: Path, size: int) -> None:
    """Write an RGBA PNG of the icon."""
    raw = bytearray()
    for y in range(size):
        raw.append(0)  # filter type: none
        for x in range(size):
            raw.extend(pixel(x, y, size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    print(f"wrote {path.relative_to(ROOT)} ({len(png)} bytes)")


def main() -> None:
    """Generate both brand assets."""
    write_png(BRAND / "icon.png", 256)
    write_png(BRAND / "icon@2x.png", 512)


if __name__ == "__main__":
    main()
