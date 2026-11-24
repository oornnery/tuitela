"""Reveal: text that appears letter by letter.

    Reveal("Hello, world")                                # typewriter, driven by the App's clock
    Reveal("ACCESS GRANTED", decode=True, on_done=next)   # random letters settle into the text, then next(m)

"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...render.anim import elapsed, frame_now, report
from ...render.buffer import Buffer
from ...render.node import UNSET, Component, Node, Rect, Text
from ...render.style import StyleLike
from .ambient import noise

DECODE_GLYPHS = "!<>-_\\/[]{}=+*^?#%&$@0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DECODE_SPREAD = 2  # frames between two letters starting to settle
DECODE_SETTLE = 12  # frames a letter scrambles before it settles
GLYPH_FRAMES = 2  # frames a scrambled glyph stays before changing
CURSOR = "▌"
REVEAL_FPS = 12  # frames per second of a Reveal that drives itself


class Reveal(Component):
    """Text revealed over time: a typewriter (one letter every `speed` frames, with a cursor) or, with
    `decode=True`, random glyphs that settle into the text from left to right.

        Reveal("Loading the future…", speed=2)
        Reveal("ACCESS GRANTED", decode=True, style="bold $success", on_done=unlock)

    It plays by itself on the App's clock (12 frames a second) from the first frame it is shown
    in, stops asking for frames once the text is whole and calls `on_done(model)` (or `on_done(model, value)`)
    then; shown again after being hidden, it plays again. `key` tells two Reveals with the same text apart.
    Without an App (a snapshot) the text is drawn whole. Its size is always the full text, so the layout does
    not move while it reveals.
    """

    __slots__ = ("cursor", "decode", "key", "on_done", "seed", "speed", "text", "value")

    def __init__(self, text: str, *, speed: int = 1, decode: bool = False, cursor: bool = True, seed: int = 0,
                 on_done: Callable | None = None, value: Any = UNSET, key: Hashable | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        if speed < 1:
            raise ValueError(f"Reveal: speed must be >= 1 (got {speed})")
        self.text, self.speed = text, speed
        self.decode, self.cursor, self.seed = decode, cursor, seed
        self.on_done, self.value, self.key = on_done, value, key

    @property
    def length(self) -> int:
        """Frames until the whole text is shown."""
        if self.decode:
            return (len(self.text) - 1) * DECODE_SPREAD * self.speed + DECODE_SETTLE
        return len(self.text) * self.speed


    def _measure(self, max_w: int) -> tuple[int, int]:
        return Text(self.text + (CURSOR if self.cursor and not self.decode else ""), style=self.style).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        key = ("reveal", self.text) if self.key is None else self.key
        seconds = elapsed(buf, key)
        frame = self.length if seconds is None else int(seconds * REVEAL_FPS)
        if frame < self.length:
            frame_now(buf, REVEAL_FPS)  # asks for the next frame
        else:
            report(buf, key, self.on_done, self.value)
        self.at(frame).render(buf, rect)

    def build(self) -> Node:
        return self.at(self.length)

    def at(self, frame: int) -> Text:
        """The text as it shows at `frame`."""
        return self._decoded(frame) if self.decode else self._typed(frame)

    def _typed(self, frame: int) -> Text:
        shown = self.text[: frame // self.speed]
        cursor = CURSOR if self.cursor and frame < self.length else ""
        return Text(shown, (cursor, "$primary"), style=self.style)

    def _decoded(self, frame: int) -> Text:
        parts: list[tuple[str, StyleLike]] = []
        for i, ch in enumerate(self.text):
            settles = i * DECODE_SPREAD * self.speed + DECODE_SETTLE
            if frame >= settles or ch.isspace():
                parts.append((ch, None))
            elif frame >= settles - DECODE_SETTLE:
                glyph = DECODE_GLYPHS[noise(self.seed, i, frame // GLYPH_FRAMES) % len(DECODE_GLYPHS)]
                parts.append((glyph, "$muted"))
            else:
                parts.append((" ", None))
        return Text(*parts, style=self.style)
