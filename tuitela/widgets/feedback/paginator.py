"""Paginator: one dot per page, the current one marked.

    Paginator(m.page, total, on_change=set_page)          # ←/→ (h/l) or a click on a dot: set_page(m, page)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...core.keys import SIDE_STEPS, Click
from ...core.state import clamp
from ...render.buffer import Buffer
from ...render.look import defaults
from ...render.node import UNSET, Rect, Text, Widget
from ...render.options import PaginatorKind

DOT_STEP = 2  # columns from one paginator dot to the next (the dot and a space)
PAGE_TARGET = 2  # a dot's click target: (tag, page)


class Paginator(Widget):
    """Page indicator: "● ○ ○" (kind="dots") or "2/5" (kind="numbers").

        Paginator(m.page, total, on_change=set_page)     # set_page(m, page)

    ←/→ (h/l) while focused or a click on a dot calls `on_change(model, page)`; in "numbers" a click goes to the
    next page (after the last: the first). With `id` and no `on_change`, each dot is a click target
    `(id, page)` and in "numbers" the whole indicator is `(id, next page)`. Left out, `kind` is the library's
    (`look.paginator`, "dots" unless set).
    """

    __slots__ = ("kind", "page", "total")
    own_targets = True

    def __init__(self, page: int, total: int, *, kind: PaginatorKind | None = None,
                 on_change: Callable | None = None, value: Any = UNSET, key: Hashable | None = None,
                 **layout) -> None:
        super().__init__(key=key, value=value, on={"change": on_change}, **layout)
        self.page, self.total = page, total
        self.kind = defaults().paginator if kind is None else kind

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            t = msg.target
            return self._mine(t, PAGE_TARGET)
        return getattr(msg, "name", None) in SIDE_STEPS

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        step = SIDE_STEPS.get(getattr(msg, "name", ""), 0)
        new = msg.target[1] if isinstance(msg, Click) else clamp(self.page + step, 0, self.total - 1)
        return None, ((("change", new),) if new != self.page else ())

    def _text(self) -> Text:
        current = "underline $primary" if self.focused and self.wired() else "$primary"
        if self.kind == "numbers":
            return Text((f"{self.page + 1}", f"bold {current}"), (f"/{self.total}", "$muted"))
        return Text(*((("●" if i == self.page else "○") + (" " if i < self.total - 1 else ""),
                       current if i == self.page else "$muted") for i in range(self.total)))

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._text().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._text().render(buf, rect)
        tag = self._tag() if self.wired() else self.id
        if tag is None or not self.total:
            return
        if self.kind == "numbers":
            buf.regions.append(((tag, (self.page + 1) % self.total), rect))
            return
        for i in range(min(self.total, (rect.w + 1) // DOT_STEP)):
            buf.regions.append(((tag, i), Rect(rect.x + i * DOT_STEP, rect.y, 1, 1)))
