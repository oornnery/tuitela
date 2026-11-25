"""Slider and `slide`, the value step it applies to a key."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...core.keys import Click
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import UNSET, Widget
from ...render.style import Style, StyleLike, is_solid

# ---------------------------------------------------------------- slider


def slide(value: float, key, *, minimum: float = 0, maximum: float = 100, step: float = 1) -> float:
    """Applies a key to a Slider value: ←/→ (or h/l) one step, pgup/pgdn ten, home/end the extremes."""
    name = getattr(key, "name", "")
    delta = {"left": -step, "h": -step, "right": step, "l": step, "pgdn": -step * 10, "pgup": step * 10}.get(name)
    if delta is not None:
        return min(maximum, max(minimum, value + delta))
    if name == "home":
        return minimum
    if name == "end":
        return maximum
    return value


SLIDER_KEYS = frozenset({"left", "h", "right", "l", "pgdn", "pgup", "home", "end"})


class Slider(Widget):
    """Bar with a knob: ━━━━●──── 42. `Slider(m.volume, on_change=set_volume)`: ←/→ (h/l) one `step`,
    pgup/pgdn ten, home/end the ends, a click jumps there; each calls `set_volume(model, new_value)`.
    With `id`, each position is a click target: (id, value). `solid=True` draws a filled bar with no knob:
    █████░░░░ 42."""

    __slots__ = ("amount", "label", "maximum", "minimum", "solid", "step")

    def __init__(self, amount: float, *, minimum: float = 0, maximum: float = 100, step: float = 1,
                 on_change: Callable | None = None, value: Any = UNSET, key: Hashable | None = None,
                 label: bool = True, solid: bool | None = None, style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, key=key, value=value, on={"change": on_change}, **layout)
        if maximum <= minimum:
            raise ValueError("Slider: maximum must be greater than minimum")
        self.amount = min(maximum, max(minimum, amount))
        self.minimum, self.maximum, self.step = minimum, maximum, step
        self.label = label
        self.solid = is_solid(solid)

    def handles(self, msg: Any) -> bool:
        if "change" not in self.on:
            return False
        if isinstance(msg, Click):
            target = msg.target
            return self._mine(target)
        return getattr(msg, "name", None) in SLIDER_KEYS

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        if isinstance(msg, Click):
            new = msg.target[1]
        else:
            new = slide(self.amount, msg, minimum=self.minimum, maximum=self.maximum, step=self.step)
        return None, ((("change", new),) if new != self.amount else ())

    def _label(self) -> str:
        return f" {self.amount:g}" if self.label else ""

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, 24), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        tail = max(len(f" {v:g}") for v in (self.minimum, self.maximum, self.amount)) if self.label else 0
        w = max(2, rect.w - tail)
        span = self.maximum - self.minimum
        pos = round((self.amount - self.minimum) / span * (w - 1))
        on = self.style if self.focused else self.style | Style(dim=True)
        if self.solid:
            filled = round((self.amount - self.minimum) / span * w)
            buf.put(rect.x, rect.y, "█" * filled, on.cell, rect)
            buf.put(rect.x + filled, rect.y, "░" * (w - filled), Style(fg="$border").cell, rect)
        else:
            buf.put(rect.x, rect.y, "━" * pos, on.cell, rect)
            buf.put(rect.x + pos, rect.y, "●", (self.style | Style(bold=True)).cell, rect)
            buf.put(rect.x + pos + 1, rect.y, "─" * (w - pos - 1), Style(fg="$border").cell, rect)
        if self.label:
            buf.put(rect.x + w, rect.y, self._label(), Style(fg="$fg" if self.focused else "$muted").cell, rect)
        if self.id is not None or "change" in self.on:
            tag = self._tag()
            for x in range(w):
                value = self.minimum + span * x / (w - 1)
                buf.regions.append(((tag, round(value, 6)), Rect(rect.x + x, rect.y, 1, 1)))
