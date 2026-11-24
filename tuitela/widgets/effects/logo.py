"""Logo: a word in big pixel letters that appears pixel by pixel, with a subtitle that decodes itself and,
optionally, rain behind it. Made for splash screens and headers; reuse it as the base of your own.

    Logo("myapp", subtitle="v1.0 · ready", rain=True)        # plays by itself on the App's clock
    Logo("myapp", subtitle="ready", hold=1.5, on_done=enter) # a splash screen: enter(m) once it was read
    Logo("ok", colors=("$success",), scale=3)                # one color, bigger pixels


The letters come from the pixel fonts in `tuitela.render.font` (`font=WIDE` by default, `SMALL`, or your
own). The pixels are scaled (`scale=`) to the largest size that fits the width, unless you fix it.
`on_done` is called once the whole animation (pixels and subtitle) has finished and `hold` more seconds have
passed: a splash screen moves on with no frame counter in its model.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...graphics.image import Pixels
from ...layout.overlay import Layers
from ...layout.stack import Center
from ...render.anim import again, elapsed, report
from ...render.buffer import Buffer
from ...render.font import WIDE, Font, grid
from ...render.geometry import Rect
from ...render.node import UNSET, Col, Node, Text
from .ambient import Rain
from .reveal import DECODE_SETTLE, DECODE_SPREAD, Reveal

COLORS = ("$primary", "$secondary", "$success", "$warning")  # one per letter, repeating
MAX_SCALE = 3  # screen pixels per glyph pixel, at most
REVEAL = 28  # frames until every pixel is on
SUBTITLE_AFTER = 8  # frames before the subtitle starts to decode
SUBTITLE_FRAMES = 1  # frames per step of the subtitle's decode
SUBTITLE_STYLE = "bold $primary on $bg"
RAIN_DENSITY = 0.25  # light, so the letters stay readable
SCATTER = 7919  # prime that spreads the order in which pixels appear
LOGO_FPS = 12  # frames per second of a Logo that drives itself


def appears_at(x: int, y: int, reveal: int) -> int:
    """Frame in which pixel (x, y) turns on: scattered, but always in the same order."""
    return (x * SCATTER + y * SCATTER * 3 + x * y) % max(1, reveal)


class Logo(Node):
    """Big pixel letters that appear pixel by pixel, with an optional `subtitle` that decodes itself and
    optional `rain` behind. Centered in its area.

    It plays by itself on the App's clock (12 frames a second) from the first frame it is shown in, asks for no
    more frames once it is whole (unless `rain` falls) and, `hold` seconds later, calls `on_done(model)` (or
    `on_done(model, value)`) once. Shown again after being hidden, it plays again; `key` tells two logos with
    the same text apart. Without an App (a snapshot) it is drawn whole.
    """

    __slots__ = ("colors", "font", "hold", "key", "on_done", "rain", "reveal", "scale", "subtitle", "text",
                 "value")

    def __init__(self, text: str, *, subtitle: str = "", colors: tuple[str, ...] = COLORS,
                 scale: int | None = None, reveal: int = REVEAL, rain: bool = False, font: Font = WIDE,
                 on_done: Callable | None = None, hold: float = 0.0, value: Any = UNSET, key: Hashable | None = None,
                 **layout) -> None:
        super().__init__(**layout)
        if not colors:
            raise ValueError("Logo: pass at least one color")
        if scale is not None and scale < 1:
            raise ValueError(f"Logo: scale must be 1 or more (got {scale})")
        if hold < 0:
            raise ValueError(f"Logo: hold cannot be negative (got {hold})")
        self.text, self.subtitle, self.colors = text, subtitle, colors
        self.scale, self.reveal, self.rain, self.font = scale, reveal, rain, font
        self.on_done, self.hold, self.value, self.key = on_done, hold, value, key

    @staticmethod
    def finish(subtitle: str = "", reveal: int = REVEAL) -> int:
        """The frame at which a logo with this subtitle is fully shown (pixels and every subtitle letter).
        A splash screen should stay up a while after it, so the subtitle can be read."""
        decode = (max(0, len(subtitle) - 1) * DECODE_SPREAD + DECODE_SETTLE) if subtitle else 0
        return max(reveal, SUBTITLE_AFTER + decode * SUBTITLE_FRAMES)


    def _scale(self, width: int) -> int:
        if self.scale is not None:
            return self.scale
        base = len(grid(self.text, self.font)[0]) if self.text else 0
        return next((s for s in range(MAX_SCALE, 0, -1) if base * s <= width), 1)

    def _pixels(self, width: int, frame: int | None) -> Pixels:
        pixels = grid(self.text, self.font, scale=self._scale(width))
        shown = [[self.colors[cell % len(self.colors)]
                  if cell is not None and (frame is None or appears_at(x, y, self.reveal) <= frame)
                  else None for x, cell in enumerate(row)] for y, row in enumerate(pixels)]
        return Pixels(shown)

    def _tree(self, width: int, frame: int | None, rain: Node | None) -> Node:
        """The logo at `frame` (None: whole), over `rain` when given."""
        parts: list[Node] = [Center(self._pixels(width, frame))]
        if self.subtitle:
            step = None if frame is None else max(0, frame - SUBTITLE_AFTER) // SUBTITLE_FRAMES
            # on the plain background, so rain behind the logo never runs through the words
            text = f" {self.subtitle} "
            sub = (Text(text, style=SUBTITLE_STYLE) if step is None else
                   Reveal(text, decode=True, cursor=False, style=SUBTITLE_STYLE).at(step))
            parts += [Text(""), Center(sub)]
        word = Col(*parts)
        if rain is None:
            return word
        return Layers(rain, Center(word, grow=1))

    def _rain(self) -> Node | None:
        return Rain(color="$primary", density=RAIN_DENSITY) if self.rain else None

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._tree(max_w, None, self._rain()).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._tree(rect.w, self._clock_frame(buf), self._rain()).render(buf, rect)

    def _clock_frame(self, buf: Buffer) -> int | None:
        """The frame on the App's clock (None: whole), asking for the next one while it plays; reports the end."""
        key = ("logo", self.text, self.subtitle) if self.key is None else self.key
        seconds = elapsed(buf, key)
        if seconds is None:
            return None
        frame, end = int(seconds * LOGO_FPS), self.finish(self.subtitle, self.reveal)
        if frame < end:
            again(buf, 1 / LOGO_FPS)
            return frame
        wait = end / LOGO_FPS + self.hold - seconds
        if wait <= 0:
            report(buf, key, self.on_done, self.value)
        elif self.on_done is not None:
            again(buf, wait)
        return None
