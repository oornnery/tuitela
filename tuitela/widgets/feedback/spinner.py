"""Spinner and `spinner`: an animated busy indicator."""

from __future__ import annotations

from ...render.anim import frame_now
from ...render.buffer import Buffer
from ...render.look import defaults
from ...render.node import Rect, Text
from ...render.options import SpinnerKind
from ...render.style import StyleLike

SPINNERS: dict[str, str] = {  # the frames of each named set, one character each
    "dots": "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏",
    "line": "|/-\\",
    "arc": "◜◠◝◞◡◟",
    "circle": "◐◓◑◒",
    "bounce": "⠁⠂⠄⡀⢀⠠⠐⠈",
    "grow": "▁▂▃▄▅▆▇█▇▆▅▄▃▂",
    "pulse": ".oOo",
    "clock": "🕛🕐🕑🕒🕓🕔🕕🕖🕗🕘🕙🕚",  # two columns wide
}
SPINNER_FPS = 12  # frames per second of a Spinner that drives itself


class Spinner(Text):
    """The waiting animation: `Spinner()` spins by itself (the App draws it again 12 times a second).
    `kind` names a set of frames ("dots", "line", "arc", "circle", "bounce", "grow", "pulse", "clock"; left out,
    the library's `look.spinner`); `frames="|/-\\"` gives your own, one character per frame."""

    inert = False  # it asks for its next frame
    __slots__ = ("frames",)

    def __init__(self, *, style: StyleLike = "$secondary", kind: SpinnerKind | None = None, frames: str | None = None,
                 **layout) -> None:
        kind = defaults().spinner if kind is None else kind
        if kind not in SPINNERS:
            raise ValueError(f"Spinner: unknown kind {kind!r} (options: {', '.join(SPINNERS)})")
        frames = SPINNERS[kind] if frames is None else frames
        super().__init__(frames[0], style=style, wrap=False, **layout)
        self.frames = frames

    def _render(self, buf: Buffer, rect: Rect) -> None:
        glyph = self.frames[frame_now(buf, SPINNER_FPS) % len(self.frames)]
        buf.put(rect.x, rect.y, glyph, self.style.cell, rect)
