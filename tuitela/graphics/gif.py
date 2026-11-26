"""GIF: a pure-Python decoder of the first frame (LZW, global and local color tables, transparency, interlace).

    width, height, rgba = read_gif(data, max_pixels)    # `decode_gif` in image.py wraps it in a Bitmap

The frame is placed on the logical screen, transparent where it does not cover it (as browsers draw the
background). Later frames are not read. Anything malformed (bad signature, LZW codes outside the table, fewer
pixels than the frame declares, more than `max_pixels`) raises ValueError with the reason.
"""

from __future__ import annotations

import struct

GIF_MAGICS = (b"GIF87a", b"GIF89a")
SCREEN = struct.Struct("<6sHHBBB")  # signature, width, height, flags, background index, aspect
DESCRIPTOR = struct.Struct("<HHHHB")  # left, top, width, height, flags
EXTENSION, IMAGE, TRAILER = 0x21, 0x2C, 0x3B
GRAPHIC_CONTROL = 0xF9
TABLE_FLAG, INTERLACE_FLAG, TRANSPARENT_FLAG = 0x80, 0x40, 0x01
TABLE_BITS = 0x07  # the color table holds 2 ** (bits + 1) entries
CONTROL_SIZE = 4  # flags, delay (2 bytes), transparent index
CONTROL_INDEX = 3
PALETTE_ENTRY = 3
PALETTE_SIZE = 256
MIN_CODE_BITS, MAX_ROOT_BITS = 1, 8
MAX_CODE_BITS = 12  # LZW codes never grow past 12 bits: the table holds 4096 strings
OPAQUE = 255
BLACK = bytes((0, 0, 0, OPAQUE))  # an index past the color table, as browsers draw it
CLEAR = bytes(4)
INTERLACE_PASSES = ((0, 8), (4, 8), (2, 4), (1, 2))  # (first row, step) of each pass
# LZW bytes read at most per pixel (and a few more): an "uncompressed" GIF sends a clear code beside each pixel,
# two codes of 9 bits; reading no further keeps the work proportional to the pixels, whatever the file holds
LZW_BYTES_PER_PIXEL, LZW_SLACK = 3, 16


class _Lzw:
    """GIF's variable-width LZW: codes start at `root + 1` bits and grow with the table up to 12 bits."""

    def __init__(self, root: int, count: int) -> None:
        self.clear, self.end, self.count = 1 << root, (1 << root) + 1, count
        self.base = [bytes((i,)) for i in range(self.clear)] + [b"", b""]  # the two control codes hold no string
        self.root = root
        self.out = bytearray()
        self._reset()

    def _reset(self) -> None:
        self.table = list(self.base)
        self.size = self.root + 1
        self.prev: bytes | None = None

    def decode(self, data: bytes) -> bytes:
        bits = held = 0
        for byte in data:
            bits |= byte << held
            held += 8
            while held >= self.size:
                code = bits & ((1 << self.size) - 1)
                bits >>= self.size
                held -= self.size
                if not self._take(code):
                    return self._done()
        return self._done()

    def _done(self) -> bytes:
        if len(self.out) < self.count:
            raise ValueError(f"truncated GIF: {len(self.out)} pixels of {self.count}")
        return bytes(self.out[: self.count])

    def _take(self, code: int) -> bool:
        """Adds the string of `code` to the output; False once there is nothing more to read."""
        if code == self.clear:
            self._reset()
            return True
        if code == self.end:
            return False
        table, prev = self.table, self.prev
        if code < len(table):
            entry = table[code]
            if prev is not None:
                self._grow(prev + entry[:1])
        elif code == len(table) and prev is not None:
            entry = prev + prev[:1]
            self._grow(entry)
        else:
            raise ValueError(f"corrupt GIF: LZW code {code} outside the table")
        self.out += entry
        self.prev = entry
        return len(self.out) < self.count

    def _grow(self, entry: bytes) -> None:
        if len(self.table) < 1 << MAX_CODE_BITS:  # a full table stays as it is until the next clear code
            self.table.append(entry)
            if len(self.table) == 1 << self.size and self.size < MAX_CODE_BITS:
                self.size += 1


def _need(data: bytes, end: int) -> None:
    if end > len(data):
        raise ValueError("truncated GIF: the data ends before the image")


def _sub_blocks(data: bytes, pos: int) -> tuple[bytes, int]:
    """The data of the sub-blocks from `pos` (each one is a length byte and that many bytes, 0 ends them)."""
    parts: list[bytes] = []
    while True:
        _need(data, pos + 1)
        length = data[pos]
        pos += 1
        if length == 0:
            return b"".join(parts), pos
        _need(data, pos + length)
        parts.append(data[pos : pos + length])
        pos += length


def _palette(data: bytes, pos: int, flags: int) -> tuple[bytes, int]:
    if not flags & TABLE_FLAG:
        return b"", pos
    end = pos + PALETTE_ENTRY * (2 << (flags & TABLE_BITS))
    _need(data, end)
    return data[pos:end], end


def _colors(palette: bytes, transparent: int | None) -> list[bytes]:
    """RGBA of each of the 256 indices: the palette's colors, then black; the transparent index is clear."""
    colors = [palette[i : i + PALETTE_ENTRY] + bytes((OPAQUE,)) for i in range(0, len(palette), PALETTE_ENTRY)]
    colors += [BLACK] * (PALETTE_SIZE - len(colors))
    if transparent is not None:
        colors[transparent] = CLEAR
    return colors


def _row_order(height: int, interlaced: bool) -> list[int]:
    """The frame row each decoded row belongs to."""
    if not interlaced:
        return list(range(height))
    return [y for first, step in INTERLACE_PASSES for y in range(first, height, step)]


def _first_frame(data: bytes, pos: int) -> tuple[int, int | None]:
    """Position of the first image descriptor and the transparent index its graphic control gives."""
    transparent = None
    while True:
        _need(data, pos + 1)
        kind = data[pos]
        if kind == IMAGE:
            return pos + 1, transparent
        if kind != EXTENSION:
            raise ValueError("GIF: no image" if kind == TRAILER else f"invalid GIF: unknown block 0x{kind:02x}")
        _need(data, pos + 2)
        label = data[pos + 1]
        body, pos = _sub_blocks(data, pos + 2)
        if label == GRAPHIC_CONTROL and len(body) >= CONTROL_SIZE and body[0] & TRANSPARENT_FLAG:
            transparent = body[CONTROL_INDEX]


def read_gif(data: bytes, max_pixels: int) -> tuple[int, int, bytes]:
    """(width, height, RGBA bytes) of the first frame of a GIF, placed on its logical screen."""
    if data[:6] not in GIF_MAGICS or len(data) < SCREEN.size:
        raise ValueError("invalid GIF: missing signature")
    _, width, height, flags, _, _ = SCREEN.unpack_from(data)
    if width == 0 or height == 0:
        raise ValueError("invalid GIF: zero dimensions")
    if width * height > max_pixels:
        raise ValueError(f"GIF too large: {width}x{height} (max {max_pixels} pixels)")
    palette, pos = _palette(data, SCREEN.size, flags)
    pos, transparent = _first_frame(data, pos)
    _need(data, pos + DESCRIPTOR.size)
    left, top, fw, fh, frame_flags = DESCRIPTOR.unpack_from(data, pos)
    if fw * fh > max_pixels:
        raise ValueError(f"GIF frame too large: {fw}x{fh} (max {max_pixels} pixels)")
    local, pos = _palette(data, pos + DESCRIPTOR.size, frame_flags)
    _need(data, pos + 1)
    root = data[pos]
    if not MIN_CODE_BITS <= root <= MAX_ROOT_BITS:
        raise ValueError(f"invalid GIF: LZW code size {root}")
    compressed, _ = _sub_blocks(data, pos + 1)
    indices = _Lzw(root, fw * fh).decode(compressed[: fw * fh * LZW_BYTES_PER_PIXEL + LZW_SLACK])
    colors = _colors(local or palette, transparent)
    canvas = bytearray(width * height * len(CLEAR))
    shown = max(0, min(fw, width - left))  # pixels of each frame row that fall on the screen
    for i, y in enumerate(_row_order(fh, bool(frame_flags & INTERLACE_FLAG))):
        if top + y >= height or not shown:
            continue
        row = b"".join(map(colors.__getitem__, indices[i * fw : i * fw + shown]))
        start = ((top + y) * width + left) * len(CLEAR)
        canvas[start : start + len(row)] = row
    return width, height, bytes(canvas)
