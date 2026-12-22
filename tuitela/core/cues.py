"""What a recorded tour draws over the frame: the pointer, a ripple where it clicked and the keys pressed (captions),
and the clock they and the cast follow. The pilot fills `Cues` while the app records with `run(tour=Tour())`; the
App draws them into what it writes (the terminal and the cast), never into the frame the pilot reads."""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

from ..render.buffer import Buffer
from ..render.style import BOLD, CellStyle, cell_style

if TYPE_CHECKING:
    from .pilot import Tour

RIPPLE_SECONDS = 0.3  # how long the ring around a click shows
CAPTION_SECONDS = 1.5  # how long a key stays in the captions after it was pressed
CAPTION_MARGIN = 1  # rows above the bottom and columns from the left of the captions
CAPTION_GAP = 1  # columns between two captions
# cells of the ripple around the clicked one: two columns to each side (cells are tall) and the rows above and below
RING = ((-2, 0), (-1, 0), (1, 0), (2, 0), (-1, -1), (0, -1), (1, -1), (-1, 1), (0, 1), (1, 1))
EPSILON = 1e-6  # seconds: a wait this short is over


class Clock:
    """The time of a tour: its pace, the cast's timestamps and when a ripple or a caption fades. Real time; a test
    gives the App another (`now()` and `async sleep(seconds)`) to run a tour without waiting."""

    def now(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class Cues:
    """The marks of a tour, each with the time it was made: where the pointer is, the last click, the captions."""

    def __init__(self, tour: Tour) -> None:
        self.tour = tour
        self.pointer: tuple[int, int] | None = None
        self.ripple: tuple[int, int, float] | None = None  # (x, y, time of the click)
        self.captions: tuple[tuple[str, float], ...] = ()  # (keys, time of the last one)

    def point(self, x: int, y: int, click: float | None = None) -> None:
        """The pointer moves to (x, y); `click` is the time of a click there, which starts a ripple."""
        self.pointer = (x, y)
        if click is not None:
            self.ripple = (x, y, click)

    def caption(self, keys: str, now: float, join: bool = False) -> None:
        """Show `keys`; with `join` they go on the last caption (the characters of one typed text)."""
        kept = tuple(c for c in self.captions if now - c[1] < CAPTION_SECONDS)
        if join and kept:
            self.captions = (*kept[:-1], (kept[-1][0] + keys, now))
        else:
            self.captions = (*kept, (keys, now))

    def next_fade(self, now: float) -> float | None:
        """Seconds until a ripple or a caption fades, or None when none will."""
        ends = [at + CAPTION_SECONDS for _, at in self.captions]
        if self.ripple is not None:
            ends.append(self.ripple[2] + RIPPLE_SECONDS)
        left = [end - now for end in ends if end - now > EPSILON]
        return min(left) if left else None

    def drawn(self, buf: Buffer, now: float) -> Buffer:
        """`buf` with the marks over it: a copy, so the pilot, screenshots and `wait_for` keep reading the app."""
        ripple = self.ripple if self.ripple is not None and now - self.ripple[2] < RIPPLE_SECONDS else None
        captions = [keys for keys, at in self.captions if now - at < CAPTION_SECONDS]
        if self.pointer is None and not captions:
            return buf
        out = Buffer(buf.w, buf.h, buf.base)
        out.chars, out.styles = buf.chars[:], buf.styles[:]
        out.cursor, out.overlays = buf.cursor, buf.overlays
        if ripple is not None:
            x, y, _ = ripple
            _paint(out, [(x + dx, y + dy) for dx, dy in RING], cell_style("$bg", "$secondary", 0))
        if self.pointer is not None:
            _paint(out, [self.pointer], cell_style("$bg", "$primary", BOLD))
        if captions:
            _draw_captions(out, captions)
        return out


def _paint(buf: Buffer, cells: list[tuple[int, int]], cs: CellStyle) -> None:
    """Give the cells on screen among `cells` the style `cs`; their characters stay."""
    for x, y in cells:
        if 0 <= x < buf.w and 0 <= y < buf.h:
            buf.styles[y * buf.w + x] = cs


def _draw_captions(buf: Buffer, captions: list[str]) -> None:
    """The captions in the bottom-left corner, the newest last; the oldest go first when they do not fit."""
    y = buf.h - 1 - CAPTION_MARGIN
    if y < 0:
        return
    chunks = [f" {keys} " for keys in captions]
    room = buf.w - CAPTION_MARGIN
    while len(chunks) > 1 and sum(len(c) + CAPTION_GAP for c in chunks) > room:
        chunks.pop(0)
    x, cs = CAPTION_MARGIN, cell_style("$fg", "$surface", BOLD)
    for chunk in chunks:
        x = buf.put(x, y, chunk, cs) + CAPTION_GAP
