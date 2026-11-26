"""Pixel payloads for terminals that draw images: a PNG encoder, sixel (DEC graphics) and iTerm2 inline images.

Everything is built from decoded RGBA pixels (a `Bitmap`), never from strings that came with the image, so no
control character of a file reaches the terminal: the only escape sequences are the frames written here.

    sixel_escape(bmp, (26, 27, 38))      # the background the transparent pixels blend with
    iterm2_escape(bmp, cols, rows)       # the terminal scales it to cols x rows cells
"""

from __future__ import annotations

import base64
import re
import struct
import zlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .image import Bitmap

RGBA = 4
CHANNEL_MAX = 255
OPAQUE = 255
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_RGBA = 6  # PNG color type: 8-bit RGBA
PNG_DEPTH = 8
NO_FILTER = b"\x00"
SIXEL_LEVELS = 6  # levels per channel: a 6x6x6 color cube, 216 of the 256 sixel registers
SIXEL_BAND = 6  # pixel rows in one sixel character
SIXEL_BASE = 63  # "?": the sixel character with no pixel set
SIXEL_PERCENT = 100  # sixel colors are given in percent
SIXEL_START = '\x1bP0;1;0q"1;1;'  # DCS, P2=1 (unset pixels keep what is there), raster attributes 1:1
SIXEL_END = "\x1b\\"
_RUN = re.compile(r"(.)\1{3,}")  # four or more equal sixels are shorter as a repeat (!n)


def encode_png(bmp: Bitmap) -> bytes:
    """An 8-bit RGBA PNG of `bmp` (no filters; zlib does the work)."""
    stride = bmp.width * RGBA
    raw = b"".join(NO_FILTER + bmp.data[y * stride : (y + 1) * stride] for y in range(bmp.height))
    header = struct.pack(">IIBBBBB", bmp.width, bmp.height, PNG_DEPTH, PNG_RGBA, 0, 0, 0)
    return PNG_SIGNATURE + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def iterm2_escape(bmp: Bitmap, cols: int, rows: int) -> str:
    """The iTerm2 inline image (OSC 1337) of `bmp` as a PNG, scaled by the terminal to cols x rows cells, the
    cursor left where it was."""
    if cols <= 0 or rows <= 0:
        raise ValueError(f"iterm2_escape: cols and rows must be > 0 (got {cols}, {rows})")
    png = encode_png(bmp)
    payload = base64.standard_b64encode(png).decode("ascii")
    keys = f"inline=1;size={len(png)};width={cols};height={rows};preserveAspectRatio=1;doNotMoveCursor=1"
    return f"\x1b]1337;File={keys}:{payload}\x07"


def _level(value: int) -> int:
    return (value * (SIXEL_LEVELS - 1) + CHANNEL_MAX // 2) // CHANNEL_MAX


def _indexes(bmp: Bitmap, bg: tuple[int, int, int]) -> bytes:
    """The color-cube register of each pixel, blended over `bg` where it is transparent."""
    data = bmp.data
    out = bytearray(bmp.width * bmp.height)
    for i in range(len(out)):
        r, g, b, a = data[i * RGBA : i * RGBA + RGBA]
        if a != OPAQUE:
            r, g, b = (bg[c] + (v - bg[c]) * a // CHANNEL_MAX for c, v in enumerate((r, g, b)))
        out[i] = (_level(r) * SIXEL_LEVELS + _level(g)) * SIXEL_LEVELS + _level(b)
    return bytes(out)


def _repeat(m: re.Match) -> str:
    return f"!{len(m[0])}{m[1]}"


def _band(indexes: bytes, width: int, top: int, height: int) -> str:
    """One band of six pixel rows: for each color in it, the row of sixels that color sets, joined by `$`
    (back to the start of the band)."""
    masks: dict[int, bytearray] = {}
    for bit in range(min(SIXEL_BAND, height - top)):
        start = (top + bit) * width
        for x, color in enumerate(indexes[start : start + width]):
            mask = masks.get(color)
            if mask is None:
                mask = masks[color] = bytearray(width)
            mask[x] |= 1 << bit
    rows = (f"#{color}" + _RUN.sub(_repeat, bytes(m + SIXEL_BASE for m in mask).decode("ascii"))
            for color, mask in sorted(masks.items()))
    return "$".join(rows)


def _palette(indexes: bytes) -> str:
    """The definition of each register used: `#n;2;r;g;b` in percent."""
    out = []
    for color in sorted(set(indexes)):
        r, g, b = color // (SIXEL_LEVELS * SIXEL_LEVELS), color // SIXEL_LEVELS % SIXEL_LEVELS, color % SIXEL_LEVELS
        out.append(f"#{color};2;" + ";".join(str(v * SIXEL_PERCENT // (SIXEL_LEVELS - 1)) for v in (r, g, b)))
    return "".join(out)


def sixel_escape(bmp: Bitmap, bg: tuple[int, int, int]) -> str:
    """The sixel image of `bmp` at its own size (one pixel per sixel pixel), its colors reduced to a 6x6x6 cube;
    transparent pixels blend with `bg`."""
    indexes = _indexes(bmp, bg)
    bands = "-".join(_band(indexes, bmp.width, top, bmp.height) for top in range(0, bmp.height, SIXEL_BAND))
    return f"{SIXEL_START}{bmp.width};{bmp.height}{_palette(indexes)}{bands}{SIXEL_END}"
