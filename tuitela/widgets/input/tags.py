"""Tags and TagsState: a row of removable labels.

    tags: TagsState = TagsState(tags=("python",))       # in the model
    Tags(m.tags, on_change=tags_changed)                # in the view: tags_changed(m, tags)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...core.keys import Click
from ...core.state import Field, Model
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import UNSET, Widget
from ...render.style import Style, StyleLike
from ...render.text import str_width

ADD_KEYS = ("enter", ",")
TAG_COLORS = ("$primary", "$secondary", "$success", "$warning")
CLOSE_WIDTH = 3  # the " × " at the end of a chip


class TagsState(Model):
    """List of tags and the text being typed. enter or comma adds; ⌫ on the empty field deletes the last one."""

    tags: tuple[str, ...] = ()
    field: Field = Field()
    hints = (("enter", "add"), ("⌫", "remove last"))

    def handles(self, key) -> bool:
        return getattr(key, "name", None) in ADD_KEYS or self.field.handles(key)

    def handle(self, key) -> TagsState:
        name = getattr(key, "name", None)  # a Paste has no name: it goes straight to the field
        if name in ADD_KEYS:
            text = self.field.value.strip()
            if not text or text in self.tags:
                return self.set(field=Field())
            return self.set(tags=self.tags + (text,), field=Field())
        if name == "backspace" and not self.field.value and self.tags:
            return self.set(tags=self.tags[:-1])
        return self.set(field=self.field.handle(key))

    def remove(self, index: int) -> TagsState:
        return self.set(tags=self.tags[:index] + self.tags[index + 1 :])


class Tags(Widget):
    """Tags as colored chips, followed by the field to type the next one.

        Tags(m.tags, on_change=tags_changed)     # tags_changed(m, tags) when a tag is added or removed

    The App routes the keys of the focused Tags (typing, enter or comma adds, ⌫ on the empty field removes the
    last) and the clicks: a click on a × removes that tag. With `id`, a × is the target `(id, index)`.
    """

    __slots__ = ("placeholder",)
    default_focus = True  # drawn without an App, the field shows its cursor

    def __init__(self, state: TagsState, *, placeholder: str = "new tag…", on_change: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, focused: bool | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, state=state, focused=focused, key=key, value=value, on={"change": on_change},
                         **layout)
        self.placeholder = placeholder

    def _removed(self, msg: Click) -> int | None:
        target = msg.target
        mine = self._mine(target)
        return target[1] if mine and isinstance(target[1], int) else None

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._removed(msg) is not None
        return self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        removed = self._removed(msg) if isinstance(msg, Click) else None
        new = state.remove(removed) if removed is not None else state.handle(msg)
        return new, ((("change", new.tags),) if new.tags != state.tags else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        x, tag = rect.x, self._tag()
        for i, label in enumerate(self.state.tags):
            chip = f" {label} × "
            if x + str_width(chip) > rect.x + rect.w - 4:
                break
            color = TAG_COLORS[i % len(TAG_COLORS)]
            end = buf.put(x, rect.y, chip, Style(fg="$bg", bg=color).cell, rect)
            buf.regions.append(((tag, i), Rect(end - CLOSE_WIDTH, rect.y, CLOSE_WIDTH, 1)))
            x = end + 1
        value = self.state.field.value
        if not value and not self.state.tags:
            buf.put(x, rect.y, self.placeholder, Style(fg="$muted").cell, rect)
        end = buf.put(x, rect.y, value, self.style.cell, rect)
        if self.focused:
            buf.put(end, rect.y, " ", Style(reverse=True).cell, rect)
