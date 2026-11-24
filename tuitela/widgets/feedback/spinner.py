"""Spinner and `spinner`: an animated busy indicator."""

from __future__ import annotations

from ...render.anim import frame_now
from ...render.buffer import Buffer
from ...render.node import Rect, Text
from ...render.style import StyleLike

SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
SPINNER_FPS = 12  # frames per second of a Spinner that drives itself


class Spinner(Text):
    """The waiting animation: `Spinner()` spins by itself (the App draws it again 12 times a second)."""

    inert = False  # it asks for its next frame
    __slots__ = ("frames",)

    def __init__(self, *, style: StyleLike = "$secondary", frames: str = SPINNER_FRAMES, **layout) -> None:
        super().__init__(frames[0], style=style, wrap=False, **layout)
        self.frames = frames

    def _render(self, buf: Buffer, rect: Rect) -> None:
        glyph = self.frames[frame_now(buf, SPINNER_FPS) % len(self.frames)]
        buf.put(rect.x, rect.y, glyph, self.style.cell, rect)


spinner = Spinner  # lowercase shortcut
