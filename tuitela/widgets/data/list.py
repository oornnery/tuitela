"""`List` and `ListState`: a list with a marked item, wired to the App (keys, clicks, wheel, `on_select`).

todos: ListState = ListState((Todo("a"), Todo("b")))                    # in the model
List(m.todos, render=item, on_select=toggle, empty="nothing to do")     # in the view: toggle(m, todo)
List(("a", "b", "c"), on_select=picked)                                 # plain items: the App keeps the index
List(m.langs, multi=True, on_change=chosen)                             # checkboxes: chosen(m, items)

`Rows` draws the rows (the marked one, the scroll) for `List` and the widgets and dialogs that list items.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from ...core.drag import DRAGGED, DROP, DROP_MARKER, Drag, drop_index
from ...core.keys import PICK_KEYS, Click, row_step
from ...core.state import Model, clamp
from ...render.buffer import Buffer
from ...render.geometry import first_shown
from ...render.node import UNSET, Node, Rect, Text, Widget
from ...render.style import Style, StyleLike, as_style
from ...render.text import str_width
from ..common import SELECTED, empty_node


class ListState(Model):
    """Items, the marked one and the chosen ones (`List(multi=True)`). Immutable: each method returns a new state.

        todos: ListState = ListState((Todo("a"), Todo("b")))     # in the model
        m.todos.current                                          # the marked item (None when empty)
        m.todos.add(item) / .remove(item) / .replace(new) / .keep(predicate) / .move(delta)
        langs: ListState = ListState(LANGS, chosen=frozenset({0}))
        m.langs.chosen_items                                     # the checked items, in order

    Keys (routed by the App to the focused `List`): ↑/↓ (k/j), pgup/pgdn, home/end; enter or space reports
    ("select", item). The index and the chosen items stay on the same items when the items change.
    """

    items: tuple = ()
    index: int = 0
    chosen: frozenset = frozenset()  # indices of the checked items

    def __post_init__(self) -> None:
        object.__setattr__(self, "items", tuple(self.items))
        object.__setattr__(self, "index", clamp(self.index, 0, max(0, len(self.items) - 1)))

    hints = (("↑/↓", "move"), ("enter", "select"))

    def __len__(self) -> int:  # `when="todos"`: a shortcut active while the list has items
        return len(self.items)

    @property
    def current(self) -> Any:
        return self.items[self.index] if self.items else None

    @property
    def chosen_items(self) -> tuple:
        return tuple(item for i, item in enumerate(self.items) if i in self.chosen)

    def toggle(self, index: int | None = None) -> ListState:
        """Check or uncheck the item at `index` (default: the marked one)."""
        i = self.index if index is None else index
        return self.set(chosen=self.chosen ^ {i}) if 0 <= i < len(self.items) else self

    def to(self, index: int) -> ListState:
        return self.set(index=index)

    def move(self, delta: int) -> ListState:
        """Move the mark by `delta` items (clamped)."""
        return self.set(index=self.index + delta)

    def with_items(self, items: Sequence[Any]) -> ListState:
        """New items; the mark and the chosen items follow their items if they are still there; else the mark
        stays in place (clamped)."""
        items = tuple(items)
        kept = {id(self.items[i]) for i in self.chosen}
        new = self.set(items=items, chosen=frozenset(i for i, item in enumerate(items) if id(item) in kept))
        current = self.current
        for i, item in enumerate(items):
            if item is current:
                return new.set(index=i)
        return new

    def add(self, item: Any) -> ListState:
        """Append `item` and mark it."""
        return self.set(items=(*self.items, item), index=len(self.items))

    def remove(self, item: Any) -> ListState:
        """Remove `item` (the first equal one); the mark stays in place."""
        if item not in self.items:
            return self
        i = self.items.index(item)
        index = self.index - 1 if i < self.index else self.index
        chosen = frozenset(c - (c > i) for c in self.chosen if c != i)
        return self.set(items=self.items[:i] + self.items[i + 1 :], index=index, chosen=chosen)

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
        return getattr(msg, "name", None) in PICK_KEYS or row_step(msg, 0, 0) is not None

    def handle(self, msg: Any) -> ListState | tuple[ListState, tuple[tuple[str, Any], ...]]:
        if getattr(msg, "name", None) in PICK_KEYS:
            return (self, (("select", self.current),)) if self.items else self
        step = row_step(msg, self.index, len(self.items))
        return self if step is None else self.to(step)


CHECK_KEYS = (" ", "a", "n")  # with multi: check the marked item, all, none
CHECKED, UNCHECKED = "[✓] ", "[ ] "
MULTI_HINTS = (("↑/↓", "move"), ("space", "check"), ("a", "all"), ("n", "none"))


class List(Widget):
    """A list with a marked item; scrolls to keep it visible.

        List(m.todos, render=item, on_select=toggle, empty="nothing to do")    # m.todos: ListState
        List(("a", "b", "c"), on_select=picked)                                # the App keeps the index
        List(m.langs, multi=True, on_change=chosen)                            # chosen(m, checked items)

    enter, space or a click on the marked item calls `on_select(model, item)` (a click on another item marks
    it first). `render(item)` returns a str or Text. The wheel moves the mark.

    `multi=True` draws a checkbox on each item: space or a click checks or unchecks it, `a` checks all, `n`
    none, and each change calls `on_change(model, items)` with the checked items (`ListState.chosen`).

    With `drag=` (a `Drag` in your model) and `id`, the clicks on the items go to your update, where the Drag
    handles them; the list shows the dragged item and where it will land, and still takes the keys.
    """

    __slots__ = ("drag", "empty", "marker", "multi", "render_item", "selected_style")

    def __init__(self, items: ListState | Sequence[Any], *, render: ItemRender | None = None,
                 on_select: Callable | None = None, on_change: Callable | None = None, multi: bool = False,
                 empty: str | Node = "", value: Any = UNSET, key: Hashable | None = None, marker: str = "›",
                 selected_style: StyleLike = SELECTED, style: StyleLike = None, drag: Drag | None = None,
                 **layout) -> None:
        state = items if isinstance(items, ListState) else ListState(tuple(items))
        super().__init__(style, state=state, key=key, value=value, on={"select": on_select, "change": on_change},
                         **layout)
        self.render_item = render
        self.multi = multi
        self.empty = empty
        self.marker = marker
        self.selected_style = as_style(selected_style)
        self.drag = drag

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        return MULTI_HINTS if self.multi else super().hints

    def wired(self) -> bool:
        return self.pinned is None  # always: even without a callback it is navigated with the keys

    def adopt(self, state: Any) -> None:
        if isinstance(state, ListState):  # the App's kept index, following the item into the new data
            self.state = state.with_items(self.state.items) if state.items != self.state.items else state

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._mine(msg.target) and self.drag is None  # with a Drag, the app decides on the press
        name = getattr(msg, "name", None)
        if self.multi and name in CHECK_KEYS:
            return True
        if name in PICK_KEYS and "select" not in self.on:
            return False
        return self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        name = getattr(msg, "name", None)
        if isinstance(msg, Click):
            i = msg.target[1]
            if self.multi:
                return self._checked(state.to(i).toggle(i))
            if i != state.index:
                return state.to(i), ()
            return state, (("select", state.current),)
        if self.multi and name in CHECK_KEYS:
            everything = frozenset(range(len(state.items)))
            new = state.toggle() if name == " " else state.set(chosen=everything if name == "a" else frozenset())
            return self._checked(new)
        return super().react(msg)

    def _checked(self, new: ListState) -> tuple[ListState, tuple[tuple[str, Any], ...]]:
        return new, ((("change", new.chosen_items),) if new.chosen != self.state.chosen else ())

    def _view(self) -> Rows:
        return Rows(self.state.items, self.state.index, render=self.render_item, style=self.style,
                    selected_style=self.selected_style, marker=self.marker, focused=self.focused,
                    id=self._tag(), drag=self.drag, checked=self.state.chosen if self.multi else None)

    def _measure(self, max_w: int) -> tuple[int, int]:
        if not self.state.items:
            return empty_node(self.empty).measure(max_w)
        return self._view()._measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if not self.state.items:
            empty_node(self.empty).render(buf, rect)
            return
        self._view()._render(buf, rect)


ItemRender = Callable[[Any], "str | Text"]


def _as_text(x: Any, render: ItemRender | None) -> Text:
    v = render(x) if render else x
    if isinstance(v, Text):
        return v
    return Text(v if isinstance(v, str) else str(v), wrap=False)


# (id(items), id(render), max_w) -> (items, render, widest item): a long tuple of items is measured once, not on
# every frame. The entry holds the items and the render, so their ids are not reused while it lives.
_WIDTHS: dict[tuple, tuple[tuple, Any, int]] = {}
WIDTH_CACHE = 16


def _widest(items: Sequence[Any], render: ItemRender | None, max_w: int) -> int:
    key = (id(items), id(render), max_w)
    found = _WIDTHS.get(key)
    if found is not None and found[0] is items and found[1] is render:
        return found[2]
    widest = max((_as_text(i, render).measure(max_w)[0] for i in items), default=0)
    if type(items) is tuple:  # a list could change in place
        if len(_WIDTHS) >= WIDTH_CACHE:
            del _WIDTHS[next(iter(_WIDTHS))]
        _WIDTHS[key] = (items, render, widest)
    return widest


class Rows(Node):
    """Rows of items with a marked one, scrolled to keep it visible: what `List`, `Select`, `Tree` and the
    dialogs draw. With `id`, each row is a click target `(id, index)`. With `drag=` (a `tuitela.drag.Drag`)
    and `id`, the dragged item is dimmed and the row under the pointer gets the insertion marker. With `checked`
    (the chosen indices), each row starts with a checkbox.
    """

    __slots__ = ("checked", "drag", "focused", "items", "marker", "natural", "render_item", "selected",
                 "selected_style")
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
        checked: frozenset | None = None,
        natural: int | None = None,
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        self.checked = checked
        self.natural = natural  # the widest item, when the owner knows it: the items are not measured
        self.items = items
        self.selected = selected
        self.render_item = render
        self.selected_style = as_style(selected_style)
        self.marker = marker
        self.focused = focused
        self.drag = drag

    def _measure(self, max_w: int) -> tuple[int, int]:
        widest = _widest(self.items, self.render_item, max_w) if self.natural is None else min(self.natural, max_w)
        return widest + self._pad(), len(self.items)

    def _pad(self) -> int:
        return str_width(self.marker) + 1 + (len(CHECKED) if self.checked is not None else 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        offset = first_shown(self.selected, rect.h)
        pad = self._pad()
        sel_style = self.selected_style if self.focused else Style(bg="$surface", bold=True)
        dragged, target = drop_index(self.drag, self.id)
        for r, idx in enumerate(range(offset, min(len(self.items), offset + rect.h))):
            self._row(buf, Rect(rect.x, rect.y + r, rect.w, 1), idx, sel_style, (dragged, target), pad)

    def _row(self, buf: Buffer, line: Rect, idx: int, sel_style: Style, drag: tuple[int | None, int | None],
             pad: int) -> None:
        """One item on its line: the mark when it is the selected one, where a drag is, its checkbox, its text."""
        dragged, target = drag
        selected = idx == self.selected
        if self.id is not None:
            buf.regions.append(((self.id, idx), line))
        t = Text(_as_text(self.items[idx], self.render_item), style=self.style, wrap=False)
        if selected:
            buf.fill(line, " ", sel_style.cell)
            buf.put(line.x, line.y, self.marker, sel_style.cell, line)
            t._force = sel_style
        if idx == dragged:
            t._force = DRAGGED
        elif idx == target:
            buf.put(line.x, line.y, DROP_MARKER, DROP.cell, line)
            t._force = DROP
        if self.checked is not None:
            on = idx in self.checked
            box = Style(fg="$success" if on else "$muted", bg=sel_style.bg if selected else None)
            buf.put(line.x + str_width(self.marker) + 1, line.y, CHECKED if on else UNCHECKED, box.cell, line)
        t.render(buf, Rect(line.x + pad, line.y, max(0, line.w - pad), 1))
