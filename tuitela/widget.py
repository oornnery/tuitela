"""widget: what you need to write your own widget, in one import.

    from tuitela.widget import Buffer, Node, Rect, Widget, frame_now

A `Node` only draws (`_measure` and `_render`), a `Widget` also takes the focus and calls back, a `Component`
builds a tree from other nodes. `Buffer` and `Rect` are what `_render` gets; `frame_now(buf, fps)` animates on the
App's clock. The rest are pieces some widgets are made of: `BrailleCanvas` (dots in a grid of cells), `Copies` (a
click target that copies its text), `slide` (a Slider's next value), `area_text` (the text of a screen area) and
`decode_png` / `decode_gif` / `decode_ppm` / `decode_svg` (pixels for `Image`). Each name loads its module on first use.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .loader import loader

if TYPE_CHECKING:  # re-exports: pyproject.toml lets F401 pass in this file
    from .core.keys import Copies
    from .core.selection import area_text
    from .graphics.image import decode_gif, decode_png, decode_ppm, decode_svg
    from .render.anim import frame_now
    from .render.buffer import Buffer
    from .render.geometry import Rect
    from .render.node import Component, Node, Widget
    from .widgets.feedback.charts import BrailleCanvas
    from .widgets.input.slider import slide

# name -> module that defines it, as in `tuitela/__init__.py`
_SOURCES = {
    "Copies": "core.keys",
    "area_text": "core.selection",
    "decode_gif": "graphics.image",
    "decode_png": "graphics.image",
    "decode_svg": "graphics.image",
    "decode_ppm": "graphics.image",
    "frame_now": "render.anim",
    "Buffer": "render.buffer",
    "Rect": "render.geometry",
    "Component": "render.node",
    "Node": "render.node",
    "Widget": "render.node",
    "BrailleCanvas": "widgets.feedback.charts",
    "slide": "widgets.input.slider",
}


__getattr__ = loader(__name__, _SOURCES)


def __dir__() -> list[str]:
    return sorted(_SOURCES)
