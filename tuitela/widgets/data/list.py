"""`List` and `ListState`: a list with a marked item, wired to the App (keys, clicks, wheel, `on_pick`).

todos: ListState = ListState((Todo("a"), Todo("b")))                    # in the model
List(m.todos, render=item, on_pick=toggle, empty="nothing to do")     # in the view: toggle(m, todo)
List(("a", "b", "c"), on_pick=picked)                                 # plain items: the App keeps the index
List(m.langs, multi=True, on_change=chosen)                             # checkboxes: chosen(m, items)
List((ListGroup("Fruits"), "apple", None, "leek"), disabled=sold_out)    # a header, a separator, muted items
List(m.food, filter=True)                                               # typing narrows the items; esc clears

`Rows` draws the rows (the marked one, the scroll) for `List` and the widgets and dialogs that list items.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

from ...core.drag import DRAGGED, DROP, DROP_MARKER, Drag, drop_index
from ...core.keys import PICK_KEYS, Click, Key, row_step
from ...core.state import Model, clamp
from ...render.buffer import Buffer
from ...render.geometry import first_shown
from ...render.node import UNSET, Node, Rect, Text, Widget
from ...render.style import Style, StyleLike, as_style
from ...render.text import str_width
from ..common import SELECTED, empty_node
from .finder import fuzzy_filter


@dataclass(frozen=True, slots=True)
class ListGroup:
    """A header among the items of a `List`: drawn in bold, never marked or picked. `None` among the items is a
    separator line, as in a `Menu`.

        List((ListGroup("Fruits"), "apple", "pear", None, ListGroup("Roots"), "carrot"))
    """

    label: str


def divider(item: Any) -> bool:
    """True for a group header or a separator: an item of a `List` that is drawn but never marked."""
    return item is None or isinstance(item, ListGroup)


class ListState(Model):
    """Items, the marked one and the chosen ones (`List(multi=True)`). Immutable: each method returns a new state.

        todos: ListState = ListState((Todo("a"), Todo("b")))     # in the model
        m.todos.current                                          # the marked item (None when empty)
        m.todos.add(item) / .remove(item) / .replace(new) / .keep(predicate) / .move(delta)
        langs: ListState = ListState(LANGS, chosen=frozenset({0}))
        m.langs.chosen_items                                     # the checked items, in order

    Keys (routed by the App to the focused `List`): ↑/↓ (k/j), pgup/pgdn, home/end; enter or space reports
    ("pick", item). The index and the chosen items stay on the same items when the items change.
    """

    items: tuple = ()
    index: int = 0
    chosen: frozenset = frozenset()  # indices of the checked items
    query: str = ""  # the text of the filter of a `List(filter=True)`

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
            return (self, (("pick", self.current),)) if self.items else self
        step = row_step(msg, self.index, len(self.items))
        return self if step is None else self.to(step)


CHECK_KEYS = (" ", "a", "n")  # with multi: check the marked item, all, none
CHECKED, UNCHECKED = "[✓] ", "[ ] "
MULTI_HINTS = (("↑/↓", "move"), ("space", "check"), ("a", "all"), ("n", "none"))
FILTER_HINTS = (("↑/↓", "move"), ("enter", "select"), ("type", "filter"), ("esc", "clear"))
FILTER_KEYS = ("backspace", "esc")  # with a filter: delete a letter, clear it
FILTER_PROMPT = "/ "
FILTER_EMPTY = "type to filter"
FILTER_LINES = 1

Events = tuple[tuple[str, Any], ...]


class Shown(NamedTuple):
    """The items a `List` draws: all of them, or the ones its filter finds (best match first)."""

    items: tuple
    positions: tuple[int, ...] | None = None  # the index in `ListState.items` of each one; None: all, in order
    where: dict[int, int] | None = None  # index in `ListState.items` -> position drawn


class List(Widget):
    """A list with a marked item; scrolls to keep it visible.

        List(m.todos, render=item, on_pick=toggle, empty="nothing to do")    # m.todos: ListState
        List(("a", "b", "c"), on_pick=picked)                                # the App keeps the index
        List(m.langs, multi=True, on_change=chosen)                            # chosen(m, checked items)
        List((ListGroup("Fruits"), "apple", None, "leek"), disabled=sold_out, filter=True)

    enter, space or a click on the marked item calls `on_pick(model, item)` (a click on another item marks
    it first). `render(item)` returns a str or Text. The wheel moves the mark.

    `multi=True` draws a checkbox on each item: space or a click checks or unchecks it, `a` checks all, `n`
    none, and each change calls `on_change(model, items)` with the checked items (`ListState.chosen`).

    A `ListGroup(label)` among the items is a header and `None` a separator line; `disabled(item)` True draws the
    item muted. The mark skips all three and a click on them does nothing. `filter=True` adds a line on top:
    typing (j and k too) narrows the items to the ones that match, best match first (`ListState.query`);
    backspace deletes a letter and esc clears it.

    With `drag=` (a `Drag` in your model) and `id`, the clicks on the items go to your update, where the Drag
    handles them; the list shows the dragged item and where it will land, and still takes the keys.
    """

    __slots__ = ("disabled", "drag", "empty", "filter", "marker", "multi", "render_item", "selected_style")

    def __init__(self, items: ListState | Sequence[Any], *, render: ItemRender | None = None,
                 on_pick: Callable | None = None, on_change: Callable | None = None, multi: bool = False,
                 disabled: Callable[[Any], bool] | None = None, filter: bool = False,  # noqa: A002
                 empty: str | Node = "", value: Any = UNSET, key: Hashable | None = None, marker: str = "›",
                 selected_style: StyleLike = SELECTED, style: StyleLike = None, drag: Drag | None = None,
                 **layout) -> None:
        state = items if isinstance(items, ListState) else ListState(tuple(items))
        super().__init__(style, state=state, key=key, value=value, on={"pick": on_pick, "change": on_change},
                         **layout)
        self.render_item = render
        self.multi = multi
        self.disabled = disabled
        self.filter = filter
        self.empty = empty
        self.marker = marker
        self.selected_style = as_style(selected_style)
        self.drag = drag

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        if self.multi:
            return MULTI_HINTS
        return FILTER_HINTS if self.filter else super().hints

    def wired(self) -> bool:
        return self.pinned is None  # always: even without a callback it is navigated with the keys

    def adopt(self, state: Any) -> None:
        if isinstance(state, ListState):  # the App's kept index, following the item into the new data
            self.state = state.with_items(self.state.items) if state.items != self.state.items else state

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._mine(msg.target) and self.drag is None  # with a Drag, the app decides on the press
        name = getattr(msg, "name", None)
        if self._filters(msg):
            return True
        if self.multi and name in CHECK_KEYS:
            return True
        if name in PICK_KEYS and "pick" not in self.on:
            return False
        return self.state.handles(msg)

    def _filters(self, msg: Any) -> bool:
        """True for a key that changes the filter: a letter (not space, which picks), backspace or esc while the
        filter has text."""
        if not self.filter or not isinstance(msg, Key):
            return False
        name = msg.name
        if name in FILTER_KEYS:
            return bool(self.state.query)
        return len(name) == 1 and name != " " and name.isprintable()

    def react(self, msg: Any) -> tuple[Any, Events]:
        state = self.state
        shown = self._shown(state)
        if isinstance(msg, Click):
            return self._click(state, shown, msg.target[1])
        if self._filters(msg):
            return self._narrow(state, msg.name), ()
        mark = self._mark(shown)
        if mark is None:
            return state, ()  # nothing can be marked
        state = state.to(self._index_at(shown, mark))
        name = getattr(msg, "name", None)
        if self.multi and name in CHECK_KEYS:
            return self._check(state, name)
        if name in PICK_KEYS:
            return state, (("pick", state.current),)
        step = row_step(msg, mark, len(shown.items))
        if step is None:
            return state, ()
        to = self._nearest(shown.items, step, 1 if step >= mark else -1)
        return state.to(self._index_at(shown, mark if to is None else to)), ()

    def _click(self, state: ListState, shown: Shown, position: int) -> tuple[ListState, Events]:
        if position >= len(shown.items) or not self._can_mark(shown.items[position]):
            return state, ()  # a header, a separator, a disabled item, or a row of a frame the filter changed
        i = self._index_at(shown, position)
        if self.multi:
            return self._checked(state.to(i).toggle(i))
        if position != self._mark(shown):
            return state.to(i), ()
        return state.to(i), (("pick", state.items[i]),)

    def _check(self, state: ListState, name: str) -> tuple[ListState, Events]:
        if name == " ":
            return self._checked(state.toggle())
        markable = (i for i, item in enumerate(state.items) if self._can_mark(item))
        return self._checked(state.set(chosen=frozenset(markable) if name == "a" else frozenset()))

    def _checked(self, new: ListState) -> tuple[ListState, Events]:
        return new, ((("change", new.chosen_items),) if new.chosen != self.state.chosen else ())

    def _narrow(self, state: ListState, name: str) -> ListState:
        """The filter after a key; the mark goes to the best match."""
        if name == "esc":
            query = ""
        elif name == "backspace":
            query = state.query[:-1]
        else:
            query = state.query + name
        new = state.set(query=query)
        if not query:
            return new
        shown = self._shown(new)
        best = self._nearest(shown.items, 0, 1)
        return new if best is None else new.to(self._index_at(shown, best))

    # ------------------------------------------------------------ what is shown and marked

    def _can_mark(self, item: Any) -> bool:
        return not divider(item) and not (self.disabled is not None and self.disabled(item))

    def _shown(self, state: ListState) -> Shown:
        if not (self.filter and state.query):
            return Shown(state.items)
        return _narrowed(state.items, self.render_item, state.query)

    @staticmethod
    def _index_at(shown: Shown, position: int) -> int:
        return position if shown.positions is None else shown.positions[position]

    def _nearest(self, items: tuple, position: int, step: int) -> int | None:
        """The position of the item that can be marked nearest to `position`, looking `step`-wise first.
        shortcut: walks over every item when none can be marked; fine for lists of choices, not for a huge list
        of disabled items."""
        for direction in (step, -step):
            i = position
            while 0 <= i < len(items):
                if self._can_mark(items[i]):
                    return i
                i += direction
        return None

    def _mark(self, shown: Shown) -> int | None:
        """The position drawn marked: the marked item, or the nearest one that can be marked."""
        index = self.state.index
        position = index if shown.where is None else shown.where.get(index, 0)
        return self._nearest(shown.items, position, 1)

    # ------------------------------------------------------------ drawing

    def _view(self, shown: Shown) -> Rows:
        chosen = self.state.chosen if self.multi else None
        if chosen is not None and shown.where is not None:
            chosen = frozenset(shown.where[i] for i in chosen if i in shown.where)
        mark = self._mark(shown)
        return Rows(shown.items, -1 if mark is None else mark, render=self.render_item, style=self.style,
                    selected_style=self.selected_style, marker=self.marker, focused=self.focused,
                    id=self._tag(), drag=self.drag, checked=chosen, disabled=self.disabled)

    def _filter_line(self) -> Text:
        query = self.state.query
        return Text((FILTER_PROMPT, "$muted"), query or (FILTER_EMPTY, "$muted"), wrap=False)

    def _measure(self, max_w: int) -> tuple[int, int]:
        shown = self._shown(self.state)
        w, h = self._view(shown)._measure(max_w) if shown.items else empty_node(self.empty).measure(max_w)
        if not self.filter:
            return w, h
        return max(w, self._filter_line().measure(max_w)[0]), h + FILTER_LINES

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.filter:
            self._filter_line().render(buf, Rect(rect.x, rect.y, rect.w, FILTER_LINES))
            rect = Rect(rect.x, rect.y + FILTER_LINES, rect.w, max(0, rect.h - FILTER_LINES))
        shown = self._shown(self.state)
        if not shown.items:
            empty_node(self.empty).render(buf, rect)
            return
        self._view(shown)._render(buf, rect)


ItemRender = Callable[[Any], "str | Text"]


def _as_text(x: Any, render: ItemRender | None) -> Text:
    if divider(x):
        return Text("" if x is None else x.label, wrap=False)
    v = render(x) if render else x
    if isinstance(v, Text):
        return v
    return Text(v if isinstance(v, str) else str(v), wrap=False)


# (id(items), id(render), max_w) -> (items, render, widest item): a long tuple of items is measured once, not on
# every frame. The entry holds the items and the render, so their ids are not reused while it lives.
_WIDTHS: dict[tuple, tuple[tuple, Any, int]] = {}
WIDTH_CACHE = 16
# (id(items), id(render), query) -> (items, render, what the filter shows): typing a letter ranks the items once
_MATCHES: dict[tuple, tuple[tuple, Any, Shown]] = {}
MATCH_CACHE = 16
GROUP_STYLE = Style(fg="$muted", bold=True)
MUTED = Style(fg="$muted")
RULE_STYLE = Style(fg="$border")
RULE = "─"


def _narrowed(items: tuple, render: ItemRender | None, query: str) -> Shown:
    """The items that match `query` (headers and separators never do), best match first."""
    key = (id(items), id(render), query)
    found = _MATCHES.get(key)
    if found is not None and found[0] is items and found[1] is render:
        return found[2]
    texts = [(_as_text(item, render).plain, i) for i, item in enumerate(items) if not divider(item)]
    positions = tuple(i for _, i in fuzzy_filter(query, texts))
    shown = Shown(tuple(items[i] for i in positions), positions, {i: p for p, i in enumerate(positions)})
    if len(_MATCHES) >= MATCH_CACHE:
        del _MATCHES[next(iter(_MATCHES))]
    _MATCHES[key] = (items, render, shown)
    return shown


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
    (the chosen indices), each row starts with a checkbox. A `ListGroup` is drawn as a header, `None` as a
    separator line and an item `disabled(item)` says True for in muted text.
    """

    __slots__ = ("checked", "disabled", "drag", "focused", "items", "marker", "natural", "render_item", "selected",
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
        disabled: Callable[[Any], bool] | None = None,
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        self.checked = checked
        self.disabled = disabled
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
        item = self.items[idx]
        if divider(item):
            _divider(buf, line, item, self.style)
            return
        if self.id is not None:
            buf.regions.append(((self.id, idx), line))
        # the marked row's text keeps the highlight on its whole width (its own background would cut it short)
        t = Text(_as_text(item, self.render_item), style=self.style | sel_style if selected else self.style, wrap=False)
        if self.disabled is not None and self.disabled(item):
            t._force = MUTED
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


def _divider(buf: Buffer, line: Rect, item: ListGroup | None, style: Style) -> None:
    """A group header or a separator line, across the row."""
    if item is None:
        buf.put(line.x, line.y, RULE * line.w, (style | RULE_STYLE).cell, line)
        return
    Text(item.label, style=style | GROUP_STYLE, wrap=False).render(buf, line)
