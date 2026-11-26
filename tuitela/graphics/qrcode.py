"""QR Code: full encoder (byte mode, versions 1 to 10, levels L/M/Q/H) and the widget.

    QRCode("https://example.com")                    # widget, black-on-white half-block
    qr_matrix("hello", level="Q")                    # tuple of bool rows (True = dark)

Steps: data bits (byte mode in UTF-8) -> blocks with Reed-Solomon over GF(256) ->
interleaving -> function patterns -> data zigzag -> the best of the 8 masks by the
standard penalty score -> format information (and version information from 7 on).
"""

from __future__ import annotations

import itertools
from functools import lru_cache
from typing import get_args

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node
from ..render.options import QRLevel
from ..render.style import Style, StyleLike, as_style

# ---------------------------------------------------------------- standard tables

LEVELS = get_args(QRLevel)
LEVEL_FORMAT_BITS = {"L": 0b01, "M": 0b00, "Q": 0b11, "H": 0b10}
MAX_VERSION = 10

# per version (1..10) and level (L, M, Q, H):
# (EC per block, group 1 blocks, data per group 1 block, group 2 blocks, data per group 2 block)
EC_BLOCKS = (
    ((7, 1, 19, 0, 0), (10, 1, 16, 0, 0), (13, 1, 13, 0, 0), (17, 1, 9, 0, 0)),
    ((10, 1, 34, 0, 0), (16, 1, 28, 0, 0), (22, 1, 22, 0, 0), (28, 1, 16, 0, 0)),
    ((15, 1, 55, 0, 0), (26, 1, 44, 0, 0), (18, 2, 17, 0, 0), (22, 2, 13, 0, 0)),
    ((20, 1, 80, 0, 0), (18, 2, 32, 0, 0), (26, 2, 24, 0, 0), (16, 4, 9, 0, 0)),
    ((26, 1, 108, 0, 0), (24, 2, 43, 0, 0), (18, 2, 15, 2, 16), (22, 2, 11, 2, 12)),
    ((18, 2, 68, 0, 0), (16, 4, 27, 0, 0), (24, 4, 19, 0, 0), (28, 4, 15, 0, 0)),
    ((20, 2, 78, 0, 0), (18, 4, 31, 0, 0), (18, 2, 14, 4, 15), (26, 4, 13, 1, 14)),
    ((24, 2, 97, 0, 0), (22, 2, 38, 2, 39), (22, 4, 18, 2, 19), (26, 4, 14, 2, 15)),
    ((30, 2, 116, 0, 0), (22, 3, 36, 2, 37), (20, 4, 16, 4, 17), (24, 4, 12, 4, 13)),
    ((18, 2, 68, 2, 69), (26, 4, 43, 1, 44), (24, 6, 19, 2, 20), (28, 6, 15, 2, 16)),
)

# alignment pattern centers per version (rows and columns)
ALIGNMENT_POSITIONS = (
    (), (6, 18), (6, 22), (6, 26), (6, 30), (6, 34), (6, 22, 38), (6, 24, 42), (6, 26, 46), (6, 28, 50),
)

GF_PRIMITIVE = 0x11D  # x^8 + x^4 + x^3 + x^2 + 1
GF_SIZE = 256
FORMAT_GENERATOR = 0x537  # BCH(15, 5)
FORMAT_MASK = 0x5412
FORMAT_EC_BITS = 10
VERSION_GENERATOR = 0x1F25  # BCH(18, 6)
VERSION_EC_BITS = 12
VERSION_INFO_FROM = 7

BYTE_MODE = 0b0100
MODE_BITS = 4
TERMINATOR_BITS = 4
PAD_BYTES = (0xEC, 0x11)
SHORT_COUNT_BITS, LONG_COUNT_BITS = 8, 16  # byte count: versions 1-9 and 10+
LONG_COUNT_FROM = 10

FINDER = 7
SEPARATED_FINDER = 8  # finder + separator
TIMING = 6  # row and column of the timing pattern
ALIGN_RADIUS = 2
MASK_COUNT = 8

# penalties (rules N1..N4)
RUN_MIN, RUN_BASE = 5, 3
BLOCK_PENALTY = 3
FINDER_PENALTY = 40
FINDER_LIKE = ((True, False, True, True, True, False, True, False, False, False, False),
               (False, False, False, False, True, False, True, True, True, False, True))
BALANCE_STEP, BALANCE_PENALTY = 5, 10

# ---------------------------------------------------------------- GF(256) and Reed-Solomon


def _gf_tables() -> tuple[tuple[int, ...], tuple[int, ...]]:
    exp, log = [0] * (GF_SIZE * 2), [0] * GF_SIZE
    x = 1
    for i in range(GF_SIZE - 1):
        exp[i], log[x] = x, i
        x <<= 1
        if x & GF_SIZE:
            x ^= GF_PRIMITIVE
    for i in range(GF_SIZE - 1, GF_SIZE * 2):
        exp[i] = exp[i - (GF_SIZE - 1)]
    return tuple(exp), tuple(log)


GF_EXP, GF_LOG = _gf_tables()


def gf_mul(a: int, b: int) -> int:
    return 0 if a == 0 or b == 0 else GF_EXP[GF_LOG[a] + GF_LOG[b]]


@lru_cache(maxsize=32)
def rs_generator(degree: int) -> tuple[int, ...]:
    """Generator polynomial (x - a^0)(x - a^1)...(x - a^(degree-1)), highest degree first."""
    poly = [1]
    for i in range(degree):
        nxt = [*poly, 0]
        for j, coef in enumerate(poly):
            nxt[j + 1] ^= gf_mul(coef, GF_EXP[i])
        poly = nxt
    return tuple(poly)


def rs_remainder(data: tuple[int, ...] | list[int], degree: int) -> tuple[int, ...]:
    """Error correction codewords: remainder of data(x) * x^degree by the generator."""
    gen = rs_generator(degree)
    rem = [0] * degree
    for value in data:
        factor = value ^ rem[0]
        rem = [*rem[1:], 0]
        for i in range(degree):
            rem[i] ^= gf_mul(gen[i + 1], factor)
    return tuple(rem)


# ---------------------------------------------------------------- format and version (BCH)


def format_bits(level: str, mask: int) -> int:
    """15 format bits (level + mask, BCH and the 0x5412 mask)."""
    data = LEVEL_FORMAT_BITS[level] << 3 | mask
    rem = data
    for _ in range(FORMAT_EC_BITS):
        rem = (rem << 1) ^ ((rem >> (FORMAT_EC_BITS - 1)) * FORMAT_GENERATOR)
    return (data << FORMAT_EC_BITS | rem) ^ FORMAT_MASK


def version_bits(version: int) -> int:
    """18 version bits (versions 7+)."""
    rem = version
    for _ in range(VERSION_EC_BITS):
        rem = (rem << 1) ^ ((rem >> (VERSION_EC_BITS - 1)) * VERSION_GENERATOR)
    return version << VERSION_EC_BITS | rem


# ---------------------------------------------------------------- data


def _data_capacity(version: int, level: str) -> int:
    _, n1, d1, n2, d2 = EC_BLOCKS[version - 1][LEVELS.index(level)]
    return n1 * d1 + n2 * d2


def _count_bits(version: int) -> int:
    return LONG_COUNT_BITS if version >= LONG_COUNT_FROM else SHORT_COUNT_BITS


def _pick_version(size: int, level: str) -> int:
    for version in range(1, MAX_VERSION + 1):
        if MODE_BITS + _count_bits(version) + size * 8 <= _data_capacity(version, level) * 8:
            return version
    raise ValueError(f"qr_matrix: text too large ({size} bytes) for version 10 at level {level}")


def _data_codewords(payload: bytes, version: int, level: str) -> list[int]:
    capacity = _data_capacity(version, level) * 8
    bits = f"{BYTE_MODE:04b}{len(payload):0{_count_bits(version)}b}" + "".join(f"{b:08b}" for b in payload)
    bits += "0" * min(TERMINATOR_BITS, capacity - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i : i + 8], 2) for i in range(0, len(bits), 8)]
    pads = capacity // 8 - len(words)
    return words + [PAD_BYTES[i % 2] for i in range(pads)]


def _interleave(data: list[int], version: int, level: str) -> list[int]:
    ec, n1, d1, n2, d2 = EC_BLOCKS[version - 1][LEVELS.index(level)]
    blocks, pos = [], 0
    for size in [d1] * n1 + [d2] * n2:
        blocks.append(data[pos : pos + size])
        pos += size
    ecs = [rs_remainder(b, ec) for b in blocks]
    out = [b[i] for i in range(max(d1, d2)) for b in blocks if i < len(b)]
    return out + [e[i] for i in range(ec) for e in ecs]


# ---------------------------------------------------------------- matrix


class _Grid:
    """Matrix under construction (local to `_build`): modules and which ones are function patterns."""

    def __init__(self, version: int) -> None:
        self.version = version
        self.size = 17 + 4 * version
        self.dark = [[False] * self.size for _ in range(self.size)]
        self.fixed = [[False] * self.size for _ in range(self.size)]

    def put(self, row: int, col: int, dark: bool) -> None:
        self.dark[row][col] = dark
        self.fixed[row][col] = True


def _draw_finders(g: _Grid) -> None:
    n = g.size
    for top, left in ((0, 0), (0, n - FINDER), (n - FINDER, 0)):
        for dr in range(-1, SEPARATED_FINDER):
            for dc in range(-1, SEPARATED_FINDER):
                r, c = top + dr, left + dc
                if 0 <= r < n and 0 <= c < n:
                    ring = max(abs(dr - 3), abs(dc - 3))
                    g.put(r, c, ring not in (2, 4))


def _draw_timing_and_alignment(g: _Grid) -> None:
    for i in range(g.size):
        if not g.fixed[TIMING][i]:
            g.put(TIMING, i, i % 2 == 0)
        if not g.fixed[i][TIMING]:
            g.put(i, TIMING, i % 2 == 0)
    centers = ALIGNMENT_POSITIONS[g.version - 1]
    corners = {(TIMING, TIMING), (TIMING, centers[-1] if centers else 0), (centers[-1] if centers else 0, TIMING)}
    for r in centers:
        for c in centers:
            if (r, c) not in corners:
                _draw_alignment(g, r, c)


def _draw_alignment(g: _Grid, r: int, c: int) -> None:
    """One alignment pattern centered at (r, c): a dark square, a light ring and a dark dot."""
    for dr in range(-ALIGN_RADIUS, ALIGN_RADIUS + 1):
        for dc in range(-ALIGN_RADIUS, ALIGN_RADIUS + 1):
            g.put(r + dr, c + dc, max(abs(dr), abs(dc)) != 1)


def _draw_format(g: _Grid, bits: int) -> None:
    """Two copies of the 15 bits (bit 0 = least significant) and the always-dark module."""
    n = g.size
    first = [(r, 8) for r in range(6)] + [(7, 8), (8, 8), (8, 7)] + [(8, 14 - i) for i in range(9, 15)]
    second = [(8, n - 1 - i) for i in range(8)] + [(n - 15 + i, 8) for i in range(8, 15)]
    for i, (r, c) in enumerate(first):
        g.put(r, c, bool(bits >> i & 1))
    for i, (r, c) in enumerate(second):
        g.put(r, c, bool(bits >> i & 1))
    g.put(n - 8, 8, True)


def _draw_version(g: _Grid) -> None:
    if g.version < VERSION_INFO_FROM:
        return
    bits = version_bits(g.version)
    for i in range(18):
        a, b = g.size - 11 + i % 3, i // 3
        dark = bool(bits >> i & 1)
        g.put(b, a, dark)
        g.put(a, b, dark)


def _place_data(g: _Grid, codewords: list[int]) -> None:
    """Bottom-up zigzag in column pairs, right to left (skipping column 6)."""
    bits = [w >> (7 - k) & 1 for w in codewords for k in range(8)]
    i, right = 0, g.size - 1
    while right >= 1:
        if right == TIMING:
            right -= 1
        i = _place_pair(g, bits, i, right)
        right -= 2


def _place_pair(g: _Grid, bits: list[int], i: int, right: int) -> int:
    """Fill the free modules of columns `right` and `right - 1` with the bits from `i` on, going up or down by
    the pair's turn; returns the next bit."""
    n = g.size
    upward = (right + 1) & 2 == 0
    for vert in range(n):
        row = n - 1 - vert if upward else vert
        for col in (right, right - 1):
            if not g.fixed[row][col]:
                g.dark[row][col] = i < len(bits) and bits[i] == 1  # remainder bits stay light
                i += 1
    return i


MASK_FUNCTIONS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
)


def _masked(g: _Grid, level: str, mask: int) -> tuple[tuple[bool, ...], ...]:
    flip = MASK_FUNCTIONS[mask]
    _draw_format(g, format_bits(level, mask))
    n = g.size
    return tuple(
        tuple(g.dark[r][c] ^ (not g.fixed[r][c] and flip(r, c)) for c in range(n)) for r in range(n)
    )


# ---------------------------------------------------------------- penalty


def _run_penalty(line: tuple[bool, ...]) -> int:
    total, run = 0, 1
    for prev, cur in itertools.pairwise(line):
        if cur == prev:
            run += 1
            continue
        total += RUN_BASE + run - RUN_MIN if run >= RUN_MIN else 0
        run = 1
    return total + (RUN_BASE + run - RUN_MIN if run >= RUN_MIN else 0)


def _finder_penalty(line: tuple[bool, ...]) -> int:
    width = len(FINDER_LIKE[0])
    hits = sum(line[i : i + width] in FINDER_LIKE for i in range(len(line) - width + 1))
    return hits * FINDER_PENALTY


def penalty(m: tuple[tuple[bool, ...], ...]) -> int:
    """Standard score (N1 runs, N2 2x2 blocks, N3 finder-like patterns, N4 balance)."""
    lines = (*m, *zip(*m, strict=True))
    score = sum(_run_penalty(line) + _finder_penalty(line) for line in lines)
    for r in range(len(m) - 1):
        for c in range(len(m[0]) - 1):
            if m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                score += BLOCK_PENALTY
    total = len(m) * len(m[0])
    dark = sum(map(sum, m))
    return score + BALANCE_PENALTY * int(abs(dark * 100 / total - 50) // BALANCE_STEP)


# ---------------------------------------------------------------- API


@lru_cache(maxsize=64)
def qr_matrix(text: str, *, level: QRLevel = "M", mask: int | None = None) -> tuple[tuple[bool, ...], ...]:
    """QR Code matrix (True = dark module), without the quiet zone.

    `mask` forces one of the 8 masks; without it the one with the lowest penalty wins.
    Raises ValueError if the text does not fit in version 10.
    """
    if level not in LEVELS:
        raise ValueError(f"qr_matrix: level must be one of {', '.join(LEVELS)} (got {level!r})")
    if mask is not None and mask not in range(MASK_COUNT):
        raise ValueError(f"qr_matrix: mask must be between 0 and 7 (got {mask!r})")
    payload = text.encode("utf-8")
    version = _pick_version(len(payload), level)
    g = _Grid(version)
    _draw_finders(g)
    _draw_timing_and_alignment(g)
    _draw_format(g, 0)  # reserves the format areas before the data
    _draw_version(g)
    _place_data(g, _interleave(_data_codewords(payload, version, level), version, level))
    if mask is not None:
        return _masked(g, level, mask)
    return min((_masked(g, level, m) for m in range(MASK_COUNT)), key=penalty)


DARK, LIGHT = "#000000", "#ffffff"
QR_CHARS = (" ", "▄", "▀", "█")  # index: dark on top * 2 + dark below


class QRCode(Node):
    """Half-block QR Code (two modules per cell row), dark on light in any theme.

        QRCode("https://example.com", level="Q")
    """

    __slots__ = ("level", "quiet_zone", "text")

    def __init__(self, text: str, *, level: QRLevel = "M", quiet_zone: int = 2, style: StyleLike = None,
                 **layout) -> None:
        super().__init__(Style(fg=DARK, bg=LIGHT) | as_style(style), **layout)
        if not isinstance(quiet_zone, int) or quiet_zone < 0:
            raise ValueError(f"QRCode: quiet_zone must be an integer >= 0 (got {quiet_zone!r})")
        qr_matrix(text, level=level)  # validates right away on creation
        self.text, self.level, self.quiet_zone = text, level, quiet_zone

    def _modules(self) -> int:
        return len(qr_matrix(self.text, level=self.level)) + 2 * self.quiet_zone

    def _measure(self, max_w: int) -> tuple[int, int]:
        size = self._modules()
        return min(size, max_w), (size + 1) // 2

    def _render(self, buf: Buffer, rect: Rect) -> None:
        for r, line in enumerate(_cell_rows(self.text, self.level, self.quiet_zone)[: rect.h]):
            buf.put(rect.x, rect.y + r, line, self.style.cell, rect)


@lru_cache(maxsize=64)
def _cell_rows(text: str, level: str, quiet_zone: int) -> tuple[str, ...]:
    m = qr_matrix(text, level=level)
    size = len(m) + 2 * quiet_zone

    def dark(r: int, c: int) -> bool:
        r, c = r - quiet_zone, c - quiet_zone
        return 0 <= r < len(m) and 0 <= c < len(m) and m[r][c]

    return tuple("".join(QR_CHARS[dark(2 * r, c) * 2 + dark(2 * r + 1, c)] for c in range(size))
                 for r in range((size + 1) // 2))
