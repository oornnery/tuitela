"""Stepper: the steps of a wizard, the current one marked.

    Stepper(("Account", "Address", "Payment"), m.step, on_change=go_to)     # go_to(m, step)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from ...core.keys import SIDE_STEPS, Click
from ...core.state import clamp
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import UNSET, Text, Widget
from ...render.style import StyleLike, is_solid
from ...render.text import str_width

STEP_TARGET = 2  # a step's click target: (tag, step)
JOIN = " ── "
SOLID_JOIN = " "  # between two steps drawn as blocks


class Stepper(Widget):
    """Step wizard header: ✓ done, ● current, ○ pending. `current == len(steps)`: all done.

        Stepper(["Account", "Address", "Payment"], m.step, on_change=go_to)    # go_to(m, step)

    With `on_change`, ←/→ (h/l) while focused or a click on a step calls `on_change(model, step)`.
    `solid=True` draws each step as a block of color, with a space between them instead of the line.
    """

    __slots__ = ("current", "solid", "steps")

    def __init__(self, steps: Sequence[str], current: int = 0, *, on_change: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, solid: bool | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, key=key, value=value, on={"change": on_change}, **layout)
        self.solid = is_solid(solid)
        if not 0 <= current <= len(steps):
            raise ValueError(f"Stepper: current must be between 0 and {len(steps)} (got {current})")
        self.steps, self.current = steps, current

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            t = msg.target
            return self._mine(t, STEP_TARGET)
        return getattr(msg, "name", None) in SIDE_STEPS

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        step = SIDE_STEPS.get(getattr(msg, "name", ""), 0)
        new = msg.target[1] if isinstance(msg, Click) else clamp(self.current + step, 0, len(self.steps) - 1)
        return None, ((("change", new),) if new != self.current else ())

    def _labels(self) -> list[tuple[str, str]]:
        if self.solid:
            return self._blocks()
        current = "bold underline $primary" if self.focused and self.wired() else "bold $primary"
        out = []
        for i, step in enumerate(self.steps):
            if i < self.current:
                out.append((f"✓ {step}", "$success"))
            elif i == self.current:
                out.append((f"● {step}", current))
            else:
                out.append((f"○ {step}", "$muted"))
        return out

    def _blocks(self) -> list[tuple[str, str]]:
        """The steps of the solid look: done in `$success`, the current one in `$primary`, the others in `$border`."""
        current = "bold underline $bg on $primary" if self.focused and self.wired() else "bold $bg on $primary"
        looks = (("✓", "$bg on $success"), ("●", current), ("○", "$fg on $border"))
        out = []
        for i, step in enumerate(self.steps):
            mark, look = looks[(i >= self.current) + (i > self.current)]
            out.append((f" {mark} {step} ", look))
        return out

    def _join(self) -> str:
        return SOLID_JOIN if self.solid else JOIN

    def _text(self) -> Text:
        parts: list[tuple[str, str]] = []
        for i, label in enumerate(self._labels()):
            if i:
                parts.append((self._join(), "$border"))
            parts.append(label)
        return Text(*parts, style=self.style, wrap=False)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._text().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._text().render(buf, rect)
        if not self.wired():
            return
        x, tag = rect.x, self._tag()
        for i, (label, _) in enumerate(self._labels()):
            w = str_width(label)
            buf.regions.append(((tag, i), Rect(x, rect.y, w, 1)))
            x += w + str_width(self._join())
