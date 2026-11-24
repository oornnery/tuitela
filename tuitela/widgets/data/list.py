"""`List` and `ListState`: a list with a marked item, wired to the App (keys, clicks, wheel, `on_select`).

todos: ListState = ListState((Todo("a"), Todo("b")))                    # in the model
List(m.todos, render=item, on_select=toggle, empty="nothing to do")     # in the view: toggle(m, todo)
List(("a", "b", "c"), on_select=picked)                                 # plain items: the App keeps the index

`Rows` draws the rows (the marked one, the scroll) for `List` and the widgets and dialogs that list items.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from ...core.drag import DRAGGED, DROP, DROP_MARKER, Drag, drop_index
from ...core.keys import PICK_KEYS, ROW_STEPS, Click, Scroll
from ...core.state import Model, clamp
from ...render.buffer import Buffer
from ...render.geometry import first_shown
from ...render.node import UNSET, Node, Rect, Text, Widget
from ...render.style import Style, StyleLike, as_style
from ...render.text import str_width
from ..common import SELECTED


class ListState(Model):
    """Items and the marked one. Immutable: each method returns a new state.

        todos: ListState = ListState((Todo("a"), Todo("b")))     # in the model
        m.todos.current                                          # the marked item (None when empty)
        m.todos.add(item) / .remove(item) / .replace(new) / .keep(predicate) / .move(delta)

    Keys (routed by the App to the focused `List`): ↑/↓ (k/j), pgup/pgdn, home/end; enter or space reports
    ("select", item). The index stays on the same item when the items change, or is clamped.
    """

    items: tuple = ()
    index: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "items", tuple(self.items))
        object.__setattr__(self, "index", clamp(self.index, 0, max(0, len(self.items) - 1)))

    hints = (("↑/↓", "move"), ("enter", "select"))

    def __len__(self) -> int:  # `when="todos"`: a shortcut active while the list has items
        return len(self.items)

    @property
    def current(self) -> Any:
        return self.items[self.index] if self.items else None

    def to(self, index: int) -> ListState:
        return self.set(index=index)

    def move(self, delta: int) -> ListState:
        """Move the mark by `delta` items (clamped)."""
        return self.set(index=self.index + delta)

    def with_items(self, items: Sequence[Any]) -> ListState:
        """New items; the mark follows the marked item if it is still there, else stays in place (clamped)."""
        items = tuple(items)
        current = self.current
        for i, item in enumerate(items):
            if item is current:
                return self.set(items=items, index=i)
        return self.set(items=items)

    def add(self, item: Any) -> ListState:
        """Append `item` and mark it."""
        return self.set(items=(*self.items, item), index=len(self.items))

    def remove(self, item: Any) -> ListState:
        """Remove `item` (the first equal one); the mark stays in place."""
        if item not in self.items:
            return self
        i = self.items.index(item)
        index = self.index - 1 if i < self.index else self.index
        return self.set(items=self.items[:i] + self.items[i + 1 :], index=index)

    def replace(self, new: Any, at: int | None = None) -> ListState:
        """Put `new` at position `at` (default: the marked item)."""
        if not self.items:
            return self
        i = self.index if at is None else at
        return self.set(items=self.items[:i] + (new,) + self.items[i + 1 :])

    def keep(self, predicate: Callable[[Any], bool]) -> ListState:
        """Only the items for which `predicate(item)` is true; the mark follows its item when it stays."""
        return self.with_items(tuple(item for item in self.items if predicate(item)))

    def handles(self, msg: Any) -> bool:
        name = getattr(msg, "name", None)
        return name in ROW_STEPS or name in ("home", "end") or name in PICK_KEYS or isinstance(msg, Scroll)

    def handle(self, msg: Any) -> ListState | tuple[ListState, tuple[tuple[str, Any], ...]]:
        if isinstance(msg, Scroll):
            return self.move(msg.delta)
        name = getattr(msg, "name", None)
        if name in PICK_KEYS:
            return (self, (("select", self.current),)) if self.items else self
        if name == "home":
            return self.to(0)
        if name == "end":
            return self.to(len(self.items) - 1)
        return self.move(ROW_STEPS.get(name, 0))


class List(Widget):
    """A list with a marked item; scrolls to keep it visible.

        List(m.todos, render=item, on_select=toggle, empty="nothing to do")    # m.todos: ListState
        List(("a", "b", "c"), on_select=picked)                                # the App keeps the index

    enter, space or a click on the marked item calls `on_select(model, item)` (a click on another item marks
    it first). `render(item)` returns a str or Text. The wheel moves the mark.

    With `drag=` (a `Drag` in your model) and `id`, the clicks on the items go to your update, where the Drag
    handles them; the list shows the dragged item and where it will land, and still takes the keys.
    """

    __slots__ = ("drag", "empty", "marker", "render_item", "selected_style")

    def __init__(self, items: ListState | Sequence[Any], *, render: ItemRender | None = None,
                 on_select: Callable | None = None, empty: str | Node = "", value: Any = UNSET,
                 key: Hashable | None = None, focused: bool | None = None, marker: str = "›",
                 selected_style: StyleLike = SELECTED, style: StyleLike = None, drag: Drag | None = None,
                 **layout) -> None:
        state = items if isinstance(items, ListState) else ListState(tuple(items))
        super().__init__(style, state=state, focused=focused, key=key, value=value, on={"select": on_select},
                         **layout)
        self.render_item = render
        self.empty = empty
        self.marker = marker
        self.selected_style = as_style(selected_style)
        self.drag = drag

    def wired(self) -> bool:
        return self.pinned is None  # always: even without a callback it is navigated with the keys

    def adopt(self, state: Any) -> None:
        if isinstance(state, ListState):  # the App's kept index, following the item into the new data
            self.state = state.with_items(self.state.items) if state.items != self.state.items else state

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._mine(msg.target) and self.drag is None  # with a Drag, the app decides on the press
        if getattr(msg, "name", None) in PICK_KEYS and "select" not in self.on:
            return False
        return self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        if isinstance(msg, Click):
            i = msg.target[1]
            if i != state.index:
                return state.to(i), ()
            return state, (("select", state.current),)
        return super().react(msg)

    def _view(self) -> Rows:
        return Rows(self.state.items, self.state.index, render=self.render_item, style=self.style,
                        selected_style=self.selected_style, marker=self.marker, focused=self.focused,
                        id=self._tag(), drag=self.drag)

    def _measure(self, max_w: int) -> tuple[int, int]:
        if not self.state.items:
            return (Text(self.empty, style="$muted") if isinstance(self.empty, str) else self.empty).measure(max_w)
        return self._view()._measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if not self.state.items:
            empty = Text(self.empty, style="$muted") if isinstance(self.empty, str) else self.empty
            empty.render(buf, rect)
            return
        self._view()._render(buf, rect)
ItemRender = Callable[[Any], "str | Text"]


def _as_text(x: Any, render: ItemRender | None) -> Text:
    v = render(x) if render else x
    if isinstance(v, Text):
        return v
    return Text(v if isinstance(v, str) else str(v), wrap=False)


class Rows(Node):
    """Rows of items with a marked one, scrolled to keep it visible: what `List`, `Select`, `Tree` and the
    dialogs draw. With `id`, each row is a click target `(id, index)`. With `drag=` (a `tuitela.drag.Drag`)
    and `id`, the dragged item is dimmed and the row under the pointer gets the insertion marker.
    """

    __slots__ = ("drag", "focused", "items", "marker", "render_item", "selected", "selected_style")
    own_targets = True

    def __init__(
        self,
        items: Sequence[Any],
        selected: int = 0,
        *,
        render: ItemRender | None = None,
        style: StyleLike = None,
        selected_style: StyleLike = SELECTED,
        marker: str = "›",
        focused: bool = True,
        drag: Drag | None = None,
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        self.items = items
        self.selected = selected
        self.render_item = render
        self.selected_style = as_style(selected_style)
        self.marker = marker
        self.focused = focused
        self.drag = drag

    def _measure(self, max_w: int) -> tuple[int, int]:
        pad = str_width(self.marker) + 1
        widths = (_as_text(i, self.render_item).measure(max_w)[0] for i in self.items)
        return max(widths, default=0) + pad, len(self.items)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        offset = first_shown(self.selected, rect.h)
        pad = str_width(self.marker) + 1
        sel_style = self.selected_style if self.focused else Style(bg="$surface", bold=True)
        dragged, target = drop_index(self.drag, self.id)
        for r, idx in enumerate(range(offset, min(len(self.items), offset + rect.h))):
            line = Rect(rect.x, rect.y + r, rect.w, 1)
            if self.id is not None:
                buf.regions.append(((self.id, idx), line))
            t = Text(_as_text(self.items[idx], self.render_item), style=self.style, wrap=False)
            if idx == self.selected:
                buf.fill(line, " ", sel_style.cell)
                buf.put(line.x, line.y, self.marker, sel_style.cell, line)
                t._force = sel_style
            if idx == dragged:
                t._force = DRAGGED
            elif idx == target:
                buf.put(line.x, line.y, DROP_MARKER, DROP.cell, line)
                t._force = DROP
            t.render(buf, Rect(line.x + pad, line.y, max(0, rect.w - pad), 1))
