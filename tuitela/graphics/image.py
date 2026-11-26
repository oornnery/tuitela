"""Images: pure-Python PNG/GIF/PPM decoders, Bitmap, Image (half-block) and Pixels (pixel art).

    Image("logo.png")                                   # path, bytes or Bitmap
    Pixels("#.#\\n.#.", {"#": "$primary", ".": None})   # pixel art

Accepted PNG: 8 bits, color types 0 (gray), 2 (RGB), 3 (palette, with tRNS), 4 (gray+alpha) and
6 (RGBA), not interlaced, all five filters. Anything else (16 bits, 1/2/4 bits, Adam7, bad CRC,
more than MAX_PIXELS pixels, chunks past the end) raises ValueError with the reason. GIF: the first frame
(`gif.py`).

Pixel protocols: `Image(protocol="kitty")` (or "sixel", "iterm2") reserves the cells and registers the picture
in `buf.overlays`; the App writes it after the frame, only when it changes. `protocol="auto"` picks the one the
terminal announces (kitty: kitty, WezTerm, Ghostty; iTerm2: iTerm2, mintty; sixel: Windows Terminal, foot, mlterm,
contour) and half-block elsewhere. The payloads are built from the decoded pixels only (`pixels.py`).
"""

from __future__ import annotations

import base64
import math
import os
import stat
import struct
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Union, get_args

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node, Text
from ..render.options import ImageProtocol
from ..render.style import CellStyle, Color, cell_style, check_color, color_mode, hex_rgb
from ..render.theme import current_theme
from .canvas import half_block
from .gif import GIF_MAGICS, read_gif
from .pixels import iterm2_escape, sixel_escape
from .svg.raster import rasterize
from .svg.read import MAX_SVG_BYTES, is_svg, parse
from .svg.screen import Screen, draw_screen, read_screen

MAX_PIXELS = 4096 * 4096  # protection against decompression bombs
MAX_FILE_BYTES = 64 * 1024 * 1024
RGBA = 4
OPAQUE = 255
CHANNEL_MAX = 255
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PPM_MAGICS = (b"P6", b"P3")
CHUNK_HEAD = struct.Struct(">I4s")
CRC = struct.Struct(">I")
IHDR_FORMAT = struct.Struct(">IIBBBBB")
PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}  # color type -> bytes per pixel (8 bits)
PNG_DEPTH = 8
PALETTE_ENTRY = 3
FILTER_COUNT = 5
KITTY_CHUNK = 4096
KITTY_CELL_PIXELS = (10, 20)  # pixels sent per cell at most: enough detail, a bounded payload
KITTY_TERMS = ("xterm-kitty", "xterm-ghostty")
KITTY_PROGRAMS = ("WezTerm", "ghostty")
ITERM2_PROGRAMS = ("iTerm.app", "mintty")
SIXEL_TERMS = ("foot", "foot-extra", "mlterm", "contour")
WINDOWS_TERMINAL = "WT_SESSION"  # set by Windows Terminal, which draws sixel since 1.22
# shortcut: sixel is not scaled by the terminal, so its size assumes this cell size in pixels; ask the terminal
# (CSI 16 t) when images come out too big or too small
SIXEL_CELL_PIXELS = (8, 16)
PROTOCOLS = get_args(ImageProtocol)
RESIZE_METHODS = ("nearest", "box")
BOX_SAMPLES = 2  # "box" averages at most this many source pixels a side per output pixel (bounds the work)
HALVES = 2  # pixels per cell vertically (half-block)
PPM_HEADER_FIELDS = 3  # width, height, max value
PPM_WHITESPACE = b" \t\r\n"


# ---------------------------------------------------------------- Bitmap


@dataclass(frozen=True)
class Bitmap:
    """Immutable RGBA image (`data` has 4 bytes per pixel, row by row).

        Bitmap.from_rows([[(255, 0, 0), (0, 0, 255, 128)]]).resize(4, 2)
    """

    width: int
    height: int
    data: bytes

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError(f"Bitmap: dimensions must be > 0 (got {self.width}x{self.height})")
        if self.width * self.height > MAX_PIXELS:
            raise ValueError(f"Bitmap: image too large ({self.width}x{self.height}, max {MAX_PIXELS} pixels)")
        if len(self.data) != self.width * self.height * RGBA:
            raise ValueError(f"Bitmap: expected {self.width * self.height * RGBA} RGBA bytes, got {len(self.data)}")

    @classmethod
    def from_rows(cls, rows: Sequence[Sequence[Sequence[int]]]) -> Bitmap:
        """Rows of (r, g, b) or (r, g, b, a) pixels, from 0 to 255."""
        widths = {len(r) for r in rows}
        if len(widths) != 1:
            raise ValueError("Bitmap.from_rows: all rows must have the same length")
        out = bytearray()
        for row in rows:
            for px in row:
                if len(px) not in (RGBA - 1, RGBA) or not all(0 <= v <= CHANNEL_MAX for v in px):
                    raise ValueError(f"Bitmap.from_rows: invalid pixel {px!r} (use (r, g, b) or (r, g, b, a), 0-255)")
                out += bytes(px) if len(px) == RGBA else bytes((*px, OPAQUE))
        return cls(widths.pop(), len(rows), bytes(out))

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        i = (y * self.width + x) * RGBA
        r, g, b, a = self.data[i : i + RGBA]
        return r, g, b, a

    def resize(self, width: int, height: int, *, method: str = "nearest") -> Bitmap:
        """New resized Bitmap: "nearest" (nearest neighbour) or "box" (area average)."""
        if method not in RESIZE_METHODS:
            raise ValueError(f"Bitmap.resize: method must be one of {', '.join(RESIZE_METHODS)} (got {method!r})")
        if (width, height) == (self.width, self.height):
            return self
        return _resize(self, width, height, method)


@lru_cache(maxsize=32)
def _resize(bmp: Bitmap, width: int, height: int, method: str) -> Bitmap:
    if width <= 0 or height <= 0:
        raise ValueError(f"Bitmap.resize: dimensions must be > 0 (got {width}x{height})")
    if method == "nearest":
        xs = [(x * bmp.width // width) * RGBA for x in range(width)]
        rows = []
        for y in range(height):
            base = (y * bmp.height // height) * bmp.width * RGBA
            rows.append(b"".join(bmp.data[base + i : base + i + RGBA] for i in xs))
        return Bitmap(width, height, b"".join(rows))
    if bmp.width > width * BOX_SAMPLES or bmp.height > height * BOX_SAMPLES:
        sampled = (min(bmp.width, width * BOX_SAMPLES), min(bmp.height, height * BOX_SAMPLES))
        bmp = _resize(bmp, *sampled, "nearest")
    out = bytearray()
    for y in range(height):
        y0, y1 = _span(y, bmp.height, height)
        for x in range(width):
            out += _box_average(bmp, _span(x, bmp.width, width), (y0, y1))
    return Bitmap(width, height, bytes(out))


def _span(i: int, src: int, dst: int) -> tuple[int, int]:
    start = i * src // dst
    return start, max(start + 1, (i + 1) * src // dst)


def _box_average(bmp: Bitmap, xs: tuple[int, int], ys: tuple[int, int]) -> bytes:
    sums = [0] * RGBA
    for y in range(*ys):
        row = y * bmp.width * RGBA
        for x in range(*xs):
            i = row + x * RGBA
            for c in range(RGBA):
                sums[c] += bmp.data[i + c]
    count = (xs[1] - xs[0]) * (ys[1] - ys[0])
    return bytes(round(s / count) for s in sums)


# ---------------------------------------------------------------- PNG


def _chunks(data: bytes):
    """(type, body) of each chunk up to IEND, checking sizes and CRC."""
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("invalid PNG: missing signature")
    pos = len(PNG_SIGNATURE)
    while pos + CHUNK_HEAD.size <= len(data):
        length, kind = CHUNK_HEAD.unpack_from(data, pos)
        start = pos + CHUNK_HEAD.size
        end = start + length
        if end + CRC.size > len(data):
            raise ValueError(f"invalid PNG: chunk {kind!r} declares {length} bytes past the end of the file")
        body = data[start:end]
        if zlib.crc32(kind + body) != CRC.unpack_from(data, end)[0]:
            raise ValueError(f"corrupt PNG: bad CRC in chunk {kind!r}")
        yield kind, body
        if kind == b"IEND":
            return
        pos = end + CRC.size
    raise ValueError("truncated PNG: missing IEND chunk")


def _header(body: bytes) -> tuple[int, int, int]:
    """(width, height, color type) after validating IHDR."""
    if len(body) != IHDR_FORMAT.size:
        raise ValueError("invalid PNG: IHDR has the wrong size")
    width, height, depth, color_type, compression, filtering, interlace = IHDR_FORMAT.unpack(body)
    if width == 0 or height == 0:
        raise ValueError("invalid PNG: zero dimensions")
    if width * height > MAX_PIXELS:
        raise ValueError(f"PNG too large: {width}x{height} (max {MAX_PIXELS} pixels)")
    if color_type not in PNG_CHANNELS:
        raise ValueError(f"PNG: color type {color_type} not supported")
    if depth != PNG_DEPTH:
        raise ValueError(f"PNG: bit depth {depth} not supported (8 bits only)")
    if interlace:
        raise ValueError("PNG: interlaced images (Adam7) are not supported")
    if compression or filtering:
        raise ValueError("invalid PNG: unknown compression or filter method")
    return width, height, color_type


def _inflate(compressed: bytes, expected: int) -> bytes:
    inflater = zlib.decompressobj()
    try:
        raw = inflater.decompress(compressed, expected + 1)  # never decompresses past what is expected
    except zlib.error as e:
        raise ValueError(f"corrupt PNG: invalid zlib data ({e})") from None
    if len(raw) != expected:
        raise ValueError(f"invalid PNG: data size {len(raw)} bytes, expected {expected}")
    return raw


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _undo_sub(line: bytearray, prior: bytes, bpp: int) -> None:
    for i in range(bpp, len(line)):
        line[i] = (line[i] + line[i - bpp]) & 0xFF


def _undo_up(line: bytearray, prior: bytes, bpp: int) -> None:
    for i in range(len(line)):
        line[i] = (line[i] + prior[i]) & 0xFF


def _undo_average(line: bytearray, prior: bytes, bpp: int) -> None:
    for i in range(len(line)):
        left = line[i - bpp] if i >= bpp else 0
        line[i] = (line[i] + ((left + prior[i]) >> 1)) & 0xFF


def _undo_paeth(line: bytearray, prior: bytes, bpp: int) -> None:
    for i in range(len(line)):
        left, up_left = (line[i - bpp], prior[i - bpp]) if i >= bpp else (0, 0)
        line[i] = (line[i] + _paeth(left, prior[i], up_left)) & 0xFF


UNFILTER = {1: _undo_sub, 2: _undo_up, 3: _undo_average, 4: _undo_paeth}  # the PNG filter types (0: none)


def _unfilter_line(kind: int, line: bytearray, prior: bytes, bpp: int) -> None:
    """Undoes a row's filter in place (the row is a new bytearray, local to the decoder)."""
    undo = UNFILTER.get(kind)
    if undo is not None:
        undo(line, prior, bpp)


def _unfilter(raw: bytes, width: int, height: int, bpp: int) -> bytes:
    stride = width * bpp
    prior = bytes(stride)
    out = []
    for y in range(height):
        start = y * (stride + 1)
        kind = raw[start]
        if kind >= FILTER_COUNT:
            raise ValueError(f"invalid PNG: filter type {kind} on row {y}")
        line = bytearray(raw[start + 1 : start + 1 + stride])
        _unfilter_line(kind, line, prior, bpp)
        prior = bytes(line)
        out.append(prior)
    return b"".join(out)


def _palette_rgba(pixels: bytes, palette: bytes, alpha: bytes) -> bytes:
    if not palette:
        raise ValueError("invalid PNG: palette image without a PLTE chunk")
    if len(palette) % PALETTE_ENTRY:
        raise ValueError("invalid PNG: PLTE size is not a multiple of 3")
    count = len(palette) // PALETTE_ENTRY
    if max(pixels) >= count:
        raise ValueError(f"invalid PNG: index {max(pixels)} outside the {count}-color palette")
    table = [palette[i * 3 : i * 3 + 3] + bytes((alpha[i] if i < len(alpha) else OPAQUE,)) for i in range(count)]
    return b"".join(table[i] for i in pixels)


def _to_rgba(pixels: bytes, color_type: int, palette: bytes, alpha: bytes) -> bytes:
    if color_type == 6:
        return pixels
    if color_type == 3:
        return _palette_rgba(pixels, palette, alpha)
    bpp = PNG_CHANNELS[color_type]
    n = len(pixels) // bpp
    out = bytearray(n * RGBA)
    if color_type == 2:
        out[0::4], out[1::4], out[2::4] = pixels[0::3], pixels[1::3], pixels[2::3]
        out[3::4] = bytes((OPAQUE,)) * n
        return bytes(out)
    gray = pixels[0::bpp]
    out[0::4] = out[1::4] = out[2::4] = gray
    out[3::4] = pixels[1::2] if color_type == 4 else bytes((OPAQUE,)) * n
    return bytes(out)


def decode_png(data: bytes) -> Bitmap:
    """Decodes an 8-bit PNG (color types 0, 2, 3, 4 and 6, not interlaced)."""
    header = None
    palette = alpha = b""
    idat = []
    for kind, body in _chunks(data):
        if header is None and kind != b"IHDR":
            raise ValueError("invalid PNG: the first chunk must be IHDR")
        if kind == b"IHDR":
            header = _header(body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            alpha = body
        elif kind == b"IDAT":
            idat.append(body)
    if header is None or not idat:
        raise ValueError("invalid PNG: no IDAT chunk")
    width, height, color_type = header
    bpp = PNG_CHANNELS[color_type]
    raw = _inflate(b"".join(idat), height * (width * bpp + 1))
    return Bitmap(width, height, _to_rgba(_unfilter(raw, width, height, bpp), color_type, palette, alpha))


def decode_svg(data: bytes) -> Bitmap:
    """Draws an SVG into pixels: shapes, paths, solid fills and strokes, groups and transforms (no gradients,
    filters, masks, CSS or font text). A screen captured by tuitela is better shown as cells: `Image` does that."""
    return Bitmap(*rasterize(parse(data)))


def decode_gif(data: bytes) -> Bitmap:
    """Decodes the first frame of a GIF (87a or 89a: color tables, transparency, interlace)."""
    return Bitmap(*read_gif(data, MAX_PIXELS))


# ---------------------------------------------------------------- PPM


def _ppm_fields(data: bytes, count: int, pos: int) -> tuple[list[int], int]:
    """`count` header numbers from `pos`, skipping whitespace and comments (#)."""
    values: list[int] = []
    while len(values) < count:
        while pos < len(data) and data[pos] in PPM_WHITESPACE:
            pos += 1
        if data[pos : pos + 1] == b"#":
            pos = data.find(b"\n", pos)
            pos = len(data) if pos < 0 else pos
            continue
        start = pos
        while pos < len(data) and data[pos : pos + 1].isdigit():
            pos += 1
        if start == pos:
            raise ValueError("invalid PPM: incomplete header")
        values.append(int(data[start:pos]))
    return values, pos


def decode_ppm(data: bytes) -> Bitmap:
    """Decodes binary (P6) or text (P3) PPM with up to 8 bits per channel."""
    magic = data[:2]
    if magic not in PPM_MAGICS:
        raise ValueError("PPM: only the P6 and P3 formats are supported")
    (width, height, maxval), pos = _ppm_fields(data, PPM_HEADER_FIELDS, 2)
    if not 0 < maxval <= CHANNEL_MAX:
        raise ValueError(f"PPM: max value {maxval} not supported (8 bits only, up to 255)")
    if width * height > MAX_PIXELS or width <= 0 or height <= 0:
        raise ValueError(f"PPM: invalid or too large dimensions ({width}x{height})")
    size = width * height * 3
    if magic == b"P6":
        samples = data[pos + 1 : pos + 1 + size]
    else:
        samples = bytes(min(int(v), maxval) for v in data[pos:].split()[:size])
    if len(samples) != size:
        raise ValueError(f"invalid PPM: data size {len(samples)}, expected {size}")
    if maxval != CHANNEL_MAX:
        samples = bytes(v * CHANNEL_MAX // maxval for v in samples)
    return Bitmap(width, height, _to_rgba(samples, 2, b"", b""))


# ---------------------------------------------------------------- cached loading

Source = Union[str, os.PathLike, bytes, Bitmap]


@lru_cache(maxsize=16)
def _decode_bytes(data: bytes) -> Bitmap:
    if data.startswith(PNG_SIGNATURE):
        return decode_png(data)
    if data[:6] in GIF_MAGICS:
        return decode_gif(data)
    if data[:2] in PPM_MAGICS:
        return decode_ppm(data)
    if is_svg(data):
        return decode_svg(data)
    raise ValueError("unknown format (use PNG, GIF, PPM or SVG)")


@lru_cache(maxsize=16)
def _screen_of(data: bytes) -> Screen | None:
    if not is_svg(data):
        return None
    try:
        return read_screen(parse(data))
    except ValueError:
        return None


@lru_cache(maxsize=16)
def _screen_path(path: str, mtime_ns: int, size: int) -> Screen | None:
    if size > MAX_SVG_BYTES:
        return None
    try:
        with open(path, "rb") as f:
            return _screen_of(f.read())
    except OSError:
        return None


def load_screen(source: Source) -> Screen | None:
    """The cells of a screen captured by tuitela (an SVG from `save_frame`), or None for anything else."""
    if isinstance(source, Bitmap):
        return None
    if isinstance(source, (bytes, bytearray)):
        return _screen_of(bytes(source))
    path = os.fspath(source)
    if not path.lower().endswith(".svg"):
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    return _screen_path(path, st.st_mtime_ns, st.st_size) if stat.S_ISREG(st.st_mode) else None


@lru_cache(maxsize=16)
def _load_path(path: str, mtime_ns: int, size: int) -> Bitmap | str:
    """Bitmap of the file, or the error message (errors are cached too until the file changes)."""
    if size > MAX_FILE_BYTES:
        return f"{path}: file too large ({size} bytes)"
    try:
        with open(path, "rb") as f:
            return _decode_bytes(f.read())
    except OSError as e:
        return f"{path}: {e.strerror or e}"
    except ValueError as e:
        return f"{path}: {e}"


def load_bitmap(source: Source) -> Bitmap | str:
    """Bitmap from a path, bytes or Bitmap; on error returns the message (does not raise)."""
    if isinstance(source, Bitmap):
        return source
    if isinstance(source, (bytes, bytearray)):
        try:
            return _decode_bytes(bytes(source))
        except ValueError as e:
            return str(e)
    path = os.fspath(source)
    try:
        st = os.stat(path)
    except OSError as e:
        return f"{path}: {e.strerror or e}"
    if not stat.S_ISREG(st.st_mode):  # opening a named pipe waits for a writer; a device may never end
        return f"{path}: not a regular file"
    return _load_path(path, st.st_mtime_ns, st.st_size)


# ---------------------------------------------------------------- Image


def fit_size(width: int, height: int, max_w: float, max_h: float) -> tuple[int, int]:
    """Size that fits in max_w x max_h keeping the aspect ratio, without upscaling."""
    scale = min(1.0, max_w / width, max_h / height)
    return max(1, math.floor(width * scale)), max(1, math.floor(height * scale))


def _blend(px: tuple[int, ...], bg: tuple[int, int, int]) -> str:
    a = px[3]
    r, g, b = (round(bg[i] + (px[i] - bg[i]) * a / CHANNEL_MAX) for i in range(3))
    return f"#{r:02x}{g:02x}{b:02x}"


CellRows = tuple[tuple[tuple[str, CellStyle], ...], ...]  # rows of (character, style) ready to draw


@lru_cache(maxsize=16)
def _image_cells(bmp: Bitmap, cols: int, rows: int, bg: str, mode: str) -> CellRows:
    """(character, style) cells of the fitted image; `mode` is part of the key because it changes SGR codes."""
    w, h = fit_size(bmp.width, bmp.height, cols, rows * HALVES)
    small = bmp.resize(w, h, method="box" if w < bmp.width else "nearest")
    back = hex_rgb(bg)
    out = []
    for r in range((h + 1) // HALVES):
        line = []
        for c in range(w):
            top = _blend(small.pixel(c, r * HALVES), back)
            bottom = _blend(small.pixel(c, r * HALVES + 1), back) if r * HALVES + 1 < h else None
            ch, fg, bgc = half_block(top, bottom) or (" ", None, None)
            line.append((ch, cell_style(fg, bgc, 0)))
        out.append(tuple(line))
    return tuple(out)


def kitty_supported() -> bool:
    """The terminal announces the kitty graphics protocol (kitty, WezTerm, Ghostty)."""
    env = os.environ
    return "KITTY_WINDOW_ID" in env or env.get("TERM") in KITTY_TERMS or env.get("TERM_PROGRAM") in KITTY_PROGRAMS


def image_protocol(protocol: ImageProtocol) -> ImageProtocol:
    """The protocol an `Image` draws with: "auto" becomes the best one the terminal announces (kitty, then
    iTerm2, then sixel), else "blocks"."""
    if protocol != "auto":
        return protocol
    if kitty_supported():
        return "kitty"
    if os.environ.get("TERM_PROGRAM") in ITERM2_PROGRAMS:
        return "iterm2"
    if WINDOWS_TERMINAL in os.environ or os.environ.get("TERM") in SIXEL_TERMS:
        return "sixel"
    return "blocks"


class Image(Node):
    """PNG/GIF/PPM image fitting the space without distortion: in half-block (two pixels per cell) or, with
    `protocol="kitty"`, "sixel" or "iterm2" ("auto": the one the terminal supports), in real pixels.

        Image("photo.png")                    # also accepts bytes or a Bitmap
        Image("photo.png", protocol="auto")   # pixels on kitty, WezTerm, Ghostty, iTerm2, Windows Terminal...
    """

    __slots__ = ("protocol", "source")

    def __init__(self, source: Source, *, protocol: ImageProtocol = "blocks", **layout) -> None:
        super().__init__(**layout)
        if protocol not in PROTOCOLS:
            raise ValueError(f"Image: protocol must be one of {', '.join(PROTOCOLS)} (got {protocol!r})")
        self.source, self.protocol = source, protocol

    def _error(self, message: str) -> Text:
        return Text(f"image: {message}", style="$error")

    def _measure(self, max_w: int) -> tuple[int, int]:
        screen = load_screen(self.source)
        if screen is not None:  # a tuitela capture: its own cells, clipped to the width
            return min(screen.width, max_w), screen.height
        bmp = load_bitmap(self.source)
        if isinstance(bmp, str):
            return self._error(bmp).measure(max_w)
        w, h = fit_size(bmp.width, bmp.height, max_w, math.inf)
        return w, (h + 1) // HALVES

    def _render(self, buf: Buffer, rect: Rect) -> None:
        screen = load_screen(self.source)
        if screen is not None:
            draw_screen(buf, rect, screen)
            return
        bmp = load_bitmap(self.source)
        if isinstance(bmp, str):
            self._error(bmp).render(buf, rect)
            return
        protocol = image_protocol(self.protocol)
        if protocol != "blocks":
            self._render_pixels(buf, rect, bmp, protocol)
            return
        cells = _image_cells(bmp, rect.w, rect.h, current_theme().bg, color_mode())
        for r, line in enumerate(cells):
            for c, (ch, cs) in enumerate(line):
                buf.put(rect.x + c, rect.y + r, ch, cs, rect)

    def _render_pixels(self, buf: Buffer, rect: Rect, bmp: Bitmap, protocol: ImageProtocol) -> None:
        w, h = fit_size(bmp.width, bmp.height, rect.w, rect.h * HALVES)
        cols, rows = w, min(rect.h, (h + 1) // HALVES)
        buf.fill(Rect(rect.x, rect.y, cols, rows), " ", cell_style(None, None, 0))  # the picture covers these
        if protocol == "kitty":
            payload = kitty_bitmap_escape(bmp, cols, rows)
        elif protocol == "iterm2":
            payload = iterm2_bitmap_escape(bmp, cols, rows)
        else:
            payload = sixel_bitmap_escape(bmp, cols, rows, current_theme().bg)
        buf.overlays.append((rect.x, rect.y, payload))


def _kitty_apc(data: bytes, keys: str) -> str:
    """APC sequences carrying `data` in base64 chunks (m=1 on all but the last)."""
    payload = base64.standard_b64encode(data).decode("ascii")
    pieces = [payload[i : i + KITTY_CHUNK] for i in range(0, len(payload), KITTY_CHUNK)] or [""]
    out = []
    for i, piece in enumerate(pieces):
        more = int(i < len(pieces) - 1)
        head = f"{keys},m={more}" if i == 0 else f"m={more}"
        out.append(f"\x1b_G{head};{piece}\x1b\\")
    return "".join(out)


@lru_cache(maxsize=16)
def kitty_bitmap_escape(bmp: Bitmap, cols: int, rows: int) -> str:
    """kitty sequence that shows `bmp` in cols x rows cells at the cursor, without moving it (C=1).
    Sent as zlib-compressed RGBA, downscaled to at most KITTY_CELL_PIXELS per cell."""
    if cols <= 0 or rows <= 0:
        raise ValueError(f"kitty_bitmap_escape: cols and rows must be > 0 (got {cols}, {rows})")
    px_w, px_h = KITTY_CELL_PIXELS
    w, h = fit_size(bmp.width, bmp.height, cols * px_w, rows * px_h)
    small = bmp.resize(w, h, method="box" if w < bmp.width else "nearest")
    keys = f"a=T,f=32,o=z,s={w},v={h},c={cols},r={rows},C=1,q=2"
    return _kitty_apc(zlib.compress(small.data), keys)


@lru_cache(maxsize=16)
def iterm2_bitmap_escape(bmp: Bitmap, cols: int, rows: int) -> str:
    """iTerm2 sequence that shows `bmp` in cols x rows cells, downscaled to at most KITTY_CELL_PIXELS per cell."""
    px_w, px_h = KITTY_CELL_PIXELS
    w, h = fit_size(bmp.width, bmp.height, cols * px_w, rows * px_h)
    return iterm2_escape(bmp.resize(w, h, method="box" if w < bmp.width else "nearest"), cols, rows)


@lru_cache(maxsize=16)
def sixel_bitmap_escape(bmp: Bitmap, cols: int, rows: int, bg: str) -> str:
    """Sixel sequence of `bmp` scaled (up or down) to fill cols x rows cells of SIXEL_CELL_PIXELS, keeping its
    aspect; transparent pixels blend with `bg`."""
    px_w, px_h = SIXEL_CELL_PIXELS
    scale = min(cols * px_w / bmp.width, rows * px_h / bmp.height)
    w, h = max(1, math.floor(bmp.width * scale)), max(1, math.floor(bmp.height * scale))
    small = bmp.resize(w, h, method="box" if w < bmp.width else "nearest")
    return sixel_escape(small, hex_rgb(bg))


def kitty_escape(png_bytes: bytes, cols: int, rows: int) -> str:
    """APC sequence of the kitty graphics protocol that shows a PNG in cols x rows cells.

    The base64 goes in 4096-byte chunks (m=1 on all but the last); q=2 silences the replies.
    """
    if cols <= 0 or rows <= 0:
        raise ValueError(f"kitty_escape: cols and rows must be > 0 (got {cols}, {rows})")
    return _kitty_apc(png_bytes, f"a=T,f=100,c={cols},r={rows},q=2")


# ---------------------------------------------------------------- Pixels

TRANSPARENT = " "


def _pixel_grid(art: str | Sequence[Sequence[Color]], colors: Mapping[str, Color] | None):
    if not isinstance(art, str):
        return tuple(tuple(row) for row in art)
    palette = dict(colors or {})
    grid = []
    for line in art.split("\n"):
        row = []
        for ch in line:
            if ch != TRANSPARENT and ch not in palette:
                raise ValueError(f"Pixels: character {ch!r} has no color in the mapping (space is transparent)")
            row.append(palette.get(ch))
        grid.append(tuple(row))
    return tuple(grid)


class Pixels(Node):
    """Half-block pixel art: a color grid (None is transparent) or text + a character -> color map.

        Pixels("#.#\\n.#.", {"#": "$primary", ".": None})
    """

    __slots__ = ("grid",)

    def __init__(self, art: str | Sequence[Sequence[Color]], colors: Mapping[str, Color] | None = None,
                 **layout) -> None:
        super().__init__(**layout)
        self.grid = _pixel_grid(art, colors)
        for row in self.grid:
            for color in row:
                check_color(color)

    def _measure(self, max_w: int) -> tuple[int, int]:
        width = max((len(r) for r in self.grid), default=0)
        return min(width, max_w), (len(self.grid) + 1) // HALVES

    def _color(self, x: int, y: int) -> Color:
        row = self.grid[y] if y < len(self.grid) else ()
        return row[x] if x < len(row) else None

    def _render(self, buf: Buffer, rect: Rect) -> None:
        width = max((len(r) for r in self.grid), default=0)
        for r in range((len(self.grid) + 1) // HALVES):
            for c in range(width):
                cell = half_block(self._color(c, r * HALVES), self._color(c, r * HALVES + 1))
                if cell is not None:
                    ch, fg, bg = cell
                    buf.put(rect.x + c, rect.y + r, ch, cell_style(fg, bg, 0), rect)
