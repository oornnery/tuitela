"""Logo: a word in big pixel letters that appears pixel by pixel, with a subtitle that decodes itself and,
optionally, rain behind it. Made for splash screens and headers; reuse it as the base of your own.

    Logo("tuitela")                                         # drawn whole, no animation
    Logo("myapp", m.frame, subtitle="v1.0 · ready", rain=True)   # animated by the frame you pass
    Logo("ok", colors=("$success",), scale=3)               # one color, bigger pixels

The letters come from the pixel fonts in `tuitela.render.font` (`font=WIDE` by default, `SMALL`, or your
own). The pixels are scaled (`scale=`) to the largest size that fits the width, unless you fix it.
`Logo.done(frame)` tells when the whole animation (pixels and subtitle) has finished, to move on from a
splash screen.
"""

from __future__ import annotations

from ..graphics.image import Pixels
from ..layout.overlay import layers
from ..layout.stack import center, col
from ..render.buffer import Buffer
from ..render.font import WIDE, Font, grid
from ..render.geometry import Rect
from ..render.node import Node, Text
from .fx import DECODE_SETTLE, DECODE_SPREAD, Rain, Reveal

COLORS = ("$primary", "$secondary", "$success", "$warning")  # one per letter, repeating
MAX_SCALE = 3  # screen pixels per glyph pixel, at most
REVEAL = 28  # frames until every pixel is on
SUBTITLE_AFTER = 8  # frames before the subtitle starts to decode
SUBTITLE_FRAMES = 1  # frames per step of the subtitle's decode
SUBTITLE_STYLE = "bold $primary on $bg"
RAIN_DENSITY = 0.25  # light, so the letters stay readable
SCATTER = 7919  # prime that spreads the order in which pixels appear


def appears_at(x: int, y: int, reveal: int) -> int:
    """Frame in which pixel (x, y) turns on: scattered, but always in the same order."""
    return (x * SCATTER + y * SCATTER * 3 + x * y) % max(1, reveal)


class Logo(Node):
    """Big pixel letters that appear pixel by pixel (`frame` counts from 0; None draws it whole), with an
    optional `subtitle` that decodes itself and optional `rain` behind. Centered in its area."""

    __slots__ = ("colors", "font", "frame", "rain", "reveal", "scale", "subtitle", "text")

    def __init__(self, text: str, frame: int | None = None, *, subtitle: str = "", colors: tuple[str, ...] = COLORS,
                 scale: int | None = None, reveal: int = REVEAL, rain: bool = False, font: Font = WIDE,
                 **layout) -> None:
        super().__init__(**layout)
        if not colors:
            raise ValueError("Logo: pass at least one color")
        if scale is not None and scale < 1:
            raise ValueError(f"Logo: scale must be 1 or more (got {scale})")
        self.text, self.frame, self.subtitle, self.colors = text, frame, subtitle, colors
        self.scale, self.reveal, self.rain, self.font = scale, reveal, rain, font

    @staticmethod
    def finish(subtitle: str = "", reveal: int = REVEAL) -> int:
        """The frame at which a logo with this subtitle is fully shown (pixels and every subtitle letter).
        A splash screen should stay up a while after it, so the subtitle can be read."""
        decode = (max(0, len(subtitle) - 1) * DECODE_SPREAD + DECODE_SETTLE) if subtitle else 0
        return max(reveal, SUBTITLE_AFTER + decode * SUBTITLE_FRAMES)

    @staticmethod
    def done(frame: int, *, subtitle: str = "", reveal: int = REVEAL) -> bool:
        """Has the animation of a logo with this subtitle finished by `frame`?"""
        return frame >= Logo.finish(subtitle, reveal)

    def _scale(self, width: int) -> int:
        if self.scale is not None:
            return self.scale
        base = len(grid(self.text, self.font)[0]) if self.text else 0
        return next((s for s in range(MAX_SCALE, 0, -1) if base * s <= width), 1)

    def _pixels(self, width: int) -> Pixels:
        pixels = grid(self.text, self.font, scale=self._scale(width))
        shown = [[self.colors[cell % len(self.colors)]
                  if cell is not None and (self.frame is None or appears_at(x, y, self.reveal) <= self.frame)
                  else None for x, cell in enumerate(row)] for y, row in enumerate(pixels)]
        return Pixels(shown)

    def _tree(self, width: int) -> Node:
        parts: list[Node] = [center(self._pixels(width))]
        if self.subtitle:
            step = None if self.frame is None else max(0, self.frame - SUBTITLE_AFTER) // SUBTITLE_FRAMES
            # on the plain background, so rain behind the logo never runs through the words
            text = f" {self.subtitle} "
            sub = (Text(text, style=SUBTITLE_STYLE) if step is None else
                   Reveal(text, step, decode=True, cursor=False, style=SUBTITLE_STYLE))
            parts += [Text(""), center(sub)]
        word = col(*parts)
        if not self.rain:
            return word
        return layers(Rain(self.frame or 0, color="$primary", density=RAIN_DENSITY), center(word, grow=1))

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._tree(max_w).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._tree(rect.w).render(buf, rect)
