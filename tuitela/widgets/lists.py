"""Navigation components: ListView, Table, Tabs, Tree, Select, Help and Toasts.

The state (selected item, active tab, open nodes) lives in your model.
With `id=...`, each item becomes a click target: `Click(target=(id, index))`.
"""

from __future__ import annotations

import csv
import io
import time
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any

from ..core.drag import DRAGGED, DROP, DROP_BAR, DROP_MARKER, Drag, drop_bar_x, drop_index
from ..core.keymap import key_from_label, keys_in_label
from ..core.keys import Click, Press
from ..core.state import Model, clamp
from ..layout.stack import Row, Spacer
from ..render.buffer import Buffer
from ..render.node import Component, Node, Rect, Text
from ..render.style import Style, StyleLike, as_style
from ..render.text import str_width, truncate
from .charts import Spinner

SELECTED = Style(fg="$bg", bg="$primary", bold=True)
SELECT_KEYS = ("up", "k", "down", "j", "home", "end", "enter", " ", "esc", "tab", "shift+tab")  # handled while open
SELECT_CLOSE_KEYS = ("esc", "tab", "shift+tab")
SELECT_OPEN_KEYS = ("enter", " ")
CLOCK_SECONDS, CLOCK_MINUTES = 1.0, 60.0  # how often a clock needs a new frame
SELECT_MARKER = " ›"  # with a leading space, so it does not touch the dropdown border
WIDTH_SAMPLE = 500  # rows measured to decide the column widths
MAX_CELL_WIDTH = 40
WIDTH_CACHE = 16
ALIGNS = ("left", "right", "center")
DRAG_PAD = 2  # columns before a draggable Table's cells: the drop marker and a space
# (rows id, count, headers) -> ((first, last row), widths).
# shortcut: replacing a middle row of a list without changing its size does not remeasure;
# pass a new list (or tuple) when the data changes.
_WIDTHS: dict = {}
ItemRender = Callable[[Any], "str | Text"]


def _as_text(x: Any, render: ItemRender | None) -> Text:
    v = render(x) if render else x
    if isinstance(v, Text):
        return v
    return Text(v if isinstance(v, str) else str(v), wrap=False)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _scroll(selected: int, height: int) -> int:
    return max(0, selected - height + 1)


class ListView(Node):
    """List with a selected item; scrolls on its own to keep the selection visible.

        ListView(todos, selected, render=lambda t: Text(t.title, style="strike $muted" if t.done else None))

    With `drag=` (a `tuitela.drag.Drag`) and `id`, the dragged item is dimmed and the row under the pointer
    gets the insertion marker.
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
        offset = _scroll(self.selected, rect.h)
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


class Table(Node):
    """Table with header, selected row, stripes and sort indicator.

    Sort the rows in your model; `sorted_by=(column, descending)` only draws the arrow.
    `align` sets each column's alignment: "left", "right" or "center".
    With `drag=` (a `tuitela.drag.Drag`) and `id`, the rows can be dragged like ListView items: the dragged row
    is dimmed and the row under the pointer gets the insertion marker (reorder with `tuitela.drag.reorder`).

        Table.from_records([{"name": "ana", "age": 31}])       # dicts or dataclasses; numbers on the right
        Table.from_csv(Path("data.csv"), zebra=True)           # or the CSV text
    """

    __slots__ = ("align", "columns", "drag", "gap", "header_style", "rows", "selected", "selected_style", "sorted_by",
                 "zebra")

    def __init__(
        self,
        columns: Sequence[str],
        rows: Sequence[Sequence[str]],
        selected: int | None = None,
        *,
        style: StyleLike = None,
        header_style: StyleLike = "bold $primary",
        selected_style: StyleLike = SELECTED,
        gap: int = 2,
        zebra: bool = False,
        sorted_by: tuple[int, bool] | None = None,
        align: Sequence[str] | None = None,
        drag: Drag | None = None,
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        if align is not None and (len(align) != len(columns) or any(a not in ALIGNS for a in align)):
            raise ValueError(f"Table: align needs one value per column, among {ALIGNS} (got {align!r})")
        self.align = align
        self.columns = columns
        self.rows = rows
        self.selected = selected
        self.header_style = as_style(header_style)
        self.selected_style = as_style(selected_style)
        self.gap = gap
        self.zebra = zebra
        self.sorted_by = sorted_by
        self.drag = drag

    @classmethod
    def from_records(cls, records: Sequence[Any], columns: Sequence[str] | None = None, **kwargs) -> Table:
        """Table from dicts or dataclasses. Columns come from the first record (or from `columns`);
        number-only columns are right-aligned, unless `align` says otherwise."""
        dicts = [asdict(r) if is_dataclass(r) and not isinstance(r, type) else r for r in records]
        if any(not isinstance(r, Mapping) for r in dicts):
            raise TypeError("Table.from_records: each record must be a dict or a dataclass")
        names = list(columns) if columns is not None else list(dicts[0]) if dicts else []
        if "align" not in kwargs and dicts:
            kwargs["align"] = ["right" if all(_is_number(r.get(c)) for r in dicts) else "left" for c in names]
        rows = tuple(tuple("" if r.get(c) is None else str(r.get(c)) for c in names) for r in dicts)
        return cls(names, rows, **kwargs)

    @classmethod
    def from_csv(cls, source: str | Path, *, delimiter: str = ",", **kwargs) -> Table:
        """Table from a CSV (a `Path` or the text). The first row is the header."""
        text = source.read_text(encoding="utf-8") if isinstance(source, Path) else source
        lines = [line for line in csv.reader(io.StringIO(text), delimiter=delimiter) if line]
        if not lines:
            raise ValueError("Table.from_csv: the CSV is empty")
        return cls(lines[0], tuple(tuple(line) for line in lines[1:]), **kwargs)

    def _headers(self) -> list[str]:
        out = list(self.columns)
        if self.sorted_by is not None:
            c, desc = self.sorted_by
            out[c] = f"{out[c]} {'▼' if desc else '▲'}"
        return out

    def _widths(self) -> list[int]:
        """Width of each column, measured on a sample of rows and cached while the data does not change."""
        rows, headers = self.rows, tuple(self._headers())
        key = (id(rows), len(rows), headers)
        ends = (rows[0], rows[-1]) if rows else ()
        hit = _WIDTHS.get(key)
        if hit is not None and all(a is b for a, b in zip(hit[0], ends, strict=True)):
            return hit[1]
        widths = [str_width(c) for c in headers]
        for r in rows[:WIDTH_SAMPLE]:
            for i, cell in enumerate(r):
                widths[i] = max(widths[i], min(MAX_CELL_WIDTH, str_width(cell)))
        if len(_WIDTHS) >= WIDTH_CACHE:
            _WIDTHS.clear()
        _WIDTHS[key] = (ends, widths)
        return widths

    def _measure(self, max_w: int) -> tuple[int, int]:
        ws = self._widths()
        pad = DRAG_PAD if self.drag is not None else 0
        return pad + sum(ws) + self.gap * (len(ws) - 1), len(self.rows) + 2

    def _line(self, buf: Buffer, y: int, rect: Rect, cells: Sequence[str], widths: list[int], cs) -> None:
        line = Rect(rect.x, y, rect.w, 1)
        x = rect.x
        for i, (cell, w) in enumerate(zip(cells, widths, strict=False)):  # a row with fewer cells is accepted
            text = truncate(cell, w)
            free = w - str_width(text)
            how = self.align[i] if self.align else "left"
            buf.put(x + (free if how == "right" else free // 2 if how == "center" else 0), y, text, cs, line)
            x += w + self.gap

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if rect.h < 3:
            return
        widths = self._widths()
        pad = DRAG_PAD if self.drag is not None else 0
        cells = Rect(rect.x + pad, rect.y, max(0, rect.w - pad), rect.h)
        self._line(buf, rect.y, cells, self._headers(), widths, (self.style | self.header_style).cell)
        if self.id is not None:
            x = cells.x
            for i, w in enumerate(widths):
                buf.regions.append(((self.id, "header", i), Rect(x, rect.y, w, 1)))
                x += w + self.gap
        buf.put(rect.x, rect.y + 1, "─" * rect.w, (self.style | Style(fg="$border")).cell, rect)
        self._body(buf, rect, cells, widths)

    def _body(self, buf: Buffer, rect: Rect, cells: Rect, widths: list[int]) -> None:
        body_h = rect.h - 2
        offset = _scroll(self.selected or 0, body_h)
        base, stripe = self.style.cell, (self.style | Style(bg="$surface")).cell
        dragged, target = drop_index(self.drag, self.id)
        for r, idx in enumerate(range(offset, min(len(self.rows), offset + body_h))):
            y = rect.y + 2 + r
            line = Rect(rect.x, y, rect.w, 1)
            cs = base
            if idx == dragged:
                cs = (self.style | DRAGGED).cell
            elif idx == target:
                cs = (self.style | DROP).cell
            elif idx == self.selected:
                cs = (self.style | self.selected_style).cell
            elif self.zebra and idx % 2:
                cs = stripe
            if cs is not base:
                buf.fill(line, " ", cs)
            if idx == target and idx != dragged:
                buf.put(line.x, y, DROP_MARKER, cs, line)
            if self.id is not None:
                buf.regions.append(((self.id, idx), line))
            self._line(buf, y, cells, self.rows[idx], widths, cs)


class Tabs(Node):
    """Tabs with the active one underlined. Takes 2 rows. With `drag=` and `id`, the dragged tab is dimmed
    and a bar shows where it will land (reorder with `tuitela.drag.reorder`)."""

    __slots__ = ("active", "drag", "labels")

    def __init__(self, labels: Sequence[str], active: int = 0, *, style: StyleLike = None,
                 drag: Drag | None = None, **layout) -> None:
        super().__init__(style, **layout)
        self.labels = labels
        self.active = active
        self.drag = drag

    def _measure(self, max_w: int) -> tuple[int, int]:
        return sum(str_width(lbl) + 2 for lbl in self.labels) + len(self.labels) - 1, 2

    def _render(self, buf: Buffer, rect: Rect) -> None:
        on = (self.style | Style(fg="$primary", bold=True)).cell
        off = (self.style | Style(fg="$muted")).cell
        line = (self.style | Style(fg="$border")).cell
        if rect.h > 1:
            buf.put(rect.x, rect.y + 1, "─" * rect.w, line, rect)
        x = rect.x
        dragged, target = drop_index(self.drag, self.id)
        for i, label in enumerate(self.labels):
            w = str_width(label) + 2
            active = i == self.active
            buf.put(x, rect.y, f" {label} ", (self.style | DRAGGED).cell if i == dragged else on if active else off,
                    rect)
            if i == target and i != dragged:
                buf.put(drop_bar_x(x, x + w, dragged, i), rect.y, DROP_BAR, DROP.cell, rect)
            if rect.h > 1 and active:
                buf.put(x, rect.y + 1, "━" * w, on, rect)
            if self.id is not None:
                buf.regions.append(((self.id, i), Rect(x, rect.y, w, min(2, rect.h))))
            x += w + 1


@dataclass(frozen=True)
class TreeNode:
    """Tree item. `key` identifies the node in `expanded` (default: the label).

    Children are either given (`children`) or loaded on demand by `load(node)`, which is only called
    while the node is expanded (once per flatten/render). A node with `load` shows as expandable before
    its children are known:

        TreeNode("src/", key="src", data=path, load=lambda n: [TreeNode(p.name) for p in n.data.iterdir()])
    """

    label: str | Text
    children: tuple[TreeNode, ...] = ()
    key: Hashable | None = None
    data: Any = field(default=None, compare=False)
    load: Callable[[TreeNode], Sequence[TreeNode]] | None = field(default=None, compare=False)

    @property
    def id(self) -> Hashable:
        return self.key if self.key is not None else self.label

    @property
    def expandable(self) -> bool:
        return bool(self.children) or self.load is not None

    def kids(self) -> tuple[TreeNode, ...]:
        """The given children, or the loaded ones (calls `load`)."""
        if self.children or self.load is None:
            return self.children
        return tuple(self.load(self))


@dataclass(frozen=True, slots=True)
class TreeRow:
    node: TreeNode
    depth: int
    prefix: str


def flatten_tree(roots: Sequence[TreeNode], expanded: frozenset | set = frozenset()) -> list[TreeRow]:
    """Visible tree rows, in order. Use the length to navigate with ↑/↓."""
    out: list[TreeRow] = []

    def walk(nodes: Sequence[TreeNode], depth: int, guides: str) -> None:
        for i, n in enumerate(nodes):
            last = i == len(nodes) - 1
            branch = "" if depth == 0 else ("└─ " if last else "├─ ")
            out.append(TreeRow(n, depth, guides + branch))
            if n.id in expanded and n.expandable:
                walk(n.kids(), depth + 1, guides + ("" if depth == 0 else ("   " if last else "│  ")))

    walk(roots, 0, "")
    return out


class Tree(Node):
    """Tree with expandable/collapsible nodes. `expanded` is a set of `TreeNode.id`.
    Nodes with `load` get their children when expanded; each Tree loads them once (measure and render share it).
    """

    __slots__ = ("_view", "expanded", "focused", "roots", "selected")
    own_targets = True

    def __init__(self, roots: Sequence[TreeNode], selected: int = 0, expanded: frozenset | set = frozenset(),
                 *, focused: bool = True, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.roots = roots
        self.selected = selected
        self.expanded = expanded
        self.focused = focused
        self._view: ListView | None = None

    def _items(self) -> list[Text]:
        out = []
        for r in flatten_tree(self.roots, self.expanded):
            n = r.node
            icon = ("▾ " if n.id in self.expanded else "▸ ") if n.expandable else "  "
            out.append(Text((r.prefix, "$border"), (icon, "$primary"), n.label, wrap=False))
        return out

    def _list(self) -> ListView:
        if self._view is None:
            self._view = ListView(self._items(), self.selected, style=self.style, marker=" ", focused=self.focused,
                                  id=self.id)
        return self._view

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._list().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._list().render(buf, rect)


class SelectState(Model):
    """A select box's options, the chosen one and whether the dropdown is open.

        mode: SelectState = SelectState(options=("auto", "manual", "off"), id="mode")     # in the model
        update.bind("mode", when=lambda m: m.focus.is_on("mode") or m.mode.open)          # in the update
        Select(m.mode, focused=m.focus.is_on("mode"))                                     # in the view
        m.mode.value                                                                      # "auto"

    Closed: enter or space opens. Open: ↑/↓ move, enter picks, esc or tab closes; a click on an option picks
    it, a click on the box toggles it and a click anywhere else closes it. Turn the app's own tab and arrow
    shortcuts off while `open` (`when=`): shortcuts run before `bind` and would take the keys from the dropdown.
    """

    options: tuple = ()
    index: int = 0
    open: bool = False
    highlighted: int = 0
    id: Hashable | None = None

    @property
    def value(self) -> Any:
        return self.options[self.index] if self.options else None

    def _option(self, target: Any) -> int | None:
        """The option index of a click target `(id, i)` of this select, or None."""
        mine = self.id is not None and isinstance(target, tuple) and len(target) == 2 and target[0] == self.id
        return target[1] if mine and isinstance(target[1], int) and 0 <= target[1] < len(self.options) else None

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self.open or (self.id is not None and msg.target == self.id)
        name = getattr(msg, "name", None)
        return name in (SELECT_KEYS if self.open else SELECT_OPEN_KEYS)

    def handle(self, msg: Any) -> SelectState:
        if isinstance(msg, Click):
            option = self._option(msg.target)
            if option is not None and self.open:
                return self.set(index=option, open=False)
            toggled = self.id is not None and msg.target == self.id
            return self.set(open=not self.open, highlighted=self.index) if toggled else self.set(open=False)
        name = getattr(msg, "name", None)
        if not self.open:
            return self.set(open=True, highlighted=self.index) if name in SELECT_OPEN_KEYS else self
        if name in ("enter", " "):
            return self.set(index=self.highlighted, open=False)
        if name in SELECT_CLOSE_KEYS:
            return self.set(open=False)
        steps = {"up": -1, "k": -1, "down": 1, "j": 1, "home": -len(self.options), "end": len(self.options)}
        return self.set(highlighted=clamp(self.highlighted + steps.get(name, 0), 0, max(0, len(self.options) - 1)))


class Select(Node):
    """Select box. Closed, it shows the value; open (`open=True`), it lists the options in a
    floating dropdown, over whatever is below (it does not push the layout).

        Select(m.mode, focused=...)                       # a SelectState: keys and clicks handled by bind
        Select(options, index, open=..., highlighted=...) # or keep the pieces in your own model
    """

    __slots__ = ("focused", "highlighted", "open", "options", "selected")
    own_targets = True

    def __init__(self, options: Sequence[str] | SelectState, selected: int = 0, *, open: bool = False,
                 focused: bool = False, highlighted: int | None = None, style: StyleLike = None, **layout) -> None:
        if isinstance(options, SelectState):
            state = options
            layout.setdefault("id", state.id)
            options, selected, open, highlighted = state.options, state.index, state.open, state.highlighted
        super().__init__(style, **layout)
        self.options = options
        self.selected = selected
        self.open = open
        self.focused = focused
        self.highlighted = selected if highlighted is None else highlighted

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max((str_width(o) for o in self.options), default=0) + 4, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        head = Rect(rect.x, rect.y, rect.w, 1)
        if self.id is not None:
            buf.regions.append((self.id, head))
        style = self.style | Style(bg="$surface")
        if self.focused:
            style = style | Style(fg="$primary", bold=True)
        buf.fill(head, " ", style.cell)
        value = self.options[self.selected] if self.options else ""
        buf.put(rect.x + 1, rect.y, truncate(value, rect.w - 4), style.cell, head)
        buf.put(rect.x + rect.w - 2, rect.y, "▴" if self.open else "▾", style.cell, head)
        if self.open and self.options:
            options = ListView(self.options, self.highlighted, style=Style(bg="$surface"), marker=SELECT_MARKER,
                               id=self.id)
            menu = Dropdown(options)
            buf.float(menu, Rect(rect.x, rect.y + 1, rect.w, len(self.options)))


class Dropdown(Node):
    """Background of a floating menu: fills the area, draws the content on top and the shadow
    (one column to the right and one row below; `shadow=False` removes it)."""

    __slots__ = ("child", "shadow")

    def __init__(self, child: Node, style: StyleLike = "$fg on $surface", *, shadow: bool = True,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.child = child
        self.shadow = shadow

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.shadow:
            buf.shadow(rect)
        buf.fill(rect, " ", self.style.cell)
        self.child.render(buf, rect)


class Help(Node):
    """Shortcut line: "↑/k up · q quit". Accepts an Update or (key, description) pairs.

    With `wrap=False` it stays on one line and shows only the shortcuts that fit whole.
    """

    __slots__ = ("pairs", "wrap")

    def __init__(self, source, *, style: StyleLike = None, wrap: bool = True, **layout) -> None:
        super().__init__(style, **layout)
        self.pairs = source.bindings() if callable(getattr(source, "bindings", None)) else list(source)
        self.wrap = wrap

    def _text(self, max_w: int | None = None) -> Text:
        parts: list = []
        used = 0
        for i, (k, desc) in enumerate(self.pairs):
            sep = " · " if i else ""
            size = str_width(f"{sep}{k} {desc}")
            if max_w is not None and used + size > max_w:
                break
            if sep:
                parts.append((sep, "$border"))
            parts += [(k, "bold $primary"), (f" {desc}", "$muted")]
            used += size
        return Text(*parts, style=self.style, wrap=max_w is None)

    def _fit(self, w: int) -> Text:
        return self._text(None if self.wrap else w)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._fit(max_w).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._fit(rect.w).render(buf, rect)
        x = rect.x
        for i, (k, desc) in enumerate(self.pairs):  # each shortcut on the first line is a button for its key
            x += str_width(" · ") if i else 0
            size = str_width(f"{k} {desc}")
            if x + size > rect.x + rect.w:
                break
            buf.regions.append((Press(key_from_label(k)), Rect(x, rect.y, size, 1)))  # the description: first key
            self._key_targets(buf, k, x, rect.y)
            x += size

    def _key_targets(self, buf: Buffer, label: str, x: int, y: int) -> None:
        """A hint that shows several keys ("↑/k/↓/j", "←↑↓→") gets one button per key, over the first."""
        for shown, name in keys_in_label(label):
            at = label.find(shown, 0)
            width = str_width(shown)
            buf.regions.append((Press(name), Rect(x + str_width(label[:at]), y, width, 1)))
            label = label[:at] + " " * len(shown) + label[at + len(shown):]  # the same text may repeat


class Clock(Node):
    """The current time, redrawn by the app as it changes: `Clock()` or `Clock("%H:%M")`."""

    __slots__ = ("format",)

    def __init__(self, format: str = "%H:%M:%S", *, style: StyleLike = "$muted", **layout) -> None:
        super().__init__(style, **layout)
        self.format = format

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, str_width(time.strftime(self.format))), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        buf.put(rect.x, rect.y, time.strftime(self.format), self.style.cell, rect)
        step = CLOCK_SECONDS if "%S" in self.format else CLOCK_MINUTES
        buf.refresh = step if buf.refresh is None else min(buf.refresh, step)


@dataclass(frozen=True)
class Toast:
    message: str
    kind: str = "info"  # info, success, warning, error
    title: str | None = None
    id: int = 0


_TOAST_COLORS = {"info": "$primary", "success": "$success", "warning": "$warning", "error": "$error"}


class Toasts(Node):
    """Notification stack. Place it with `Overlay(Toasts(...), align="right", valign="bottom")`."""

    __slots__ = ("items", "toast_width")

    def __init__(self, items: Sequence[Toast], *, width: int = 40, **layout) -> None:
        super().__init__(**layout)
        self.items = items
        self.toast_width = width

    def _texts(self, w: int) -> list[Text]:
        out = []
        for t in self.items:
            color = _TOAST_COLORS.get(t.kind, "$primary")
            parts = [(f"{t.title}\n", f"bold {color}")] if t.title else []
            out.append(Text(*parts, t.message, style=Style(bg="$surface", fg="$fg")))
        return out

    def _measure(self, max_w: int) -> tuple[int, int]:
        w = min(self.toast_width, max_w)
        hs = [t.measure(w - 3)[1] + 2 for t in self._texts(w)]
        return w, sum(hs) + max(0, len(hs) - 1)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        y = rect.y
        for toast, t in zip(self.items, self._texts(rect.w), strict=True):
            h = t.measure(rect.w - 3)[1] + 2
            area = Rect(rect.x, y, rect.w, min(h, rect.y + rect.h - y))
            buf.fill(area, " ", Style(fg="$fg", bg="$surface").cell)
            bar = Style(fg=_TOAST_COLORS.get(toast.kind, "$primary"), bg="$surface").cell
            for yy in range(area.y, area.y + area.h):
                buf.put(area.x, yy, "▌", bar, area)
            t.render(buf, area.inset(1, 1, 1, 2))
            y += h + 1


class Header(Component):
    """Standard header: [spinner] title · subtitle ............ right  clock.
    `clock=True` shows the current time (or pass a format, e.g. `clock="%H:%M"`)."""

    __slots__ = ("clock", "right", "spinner_frame", "subtitle", "title")

    def __init__(self, title: str, subtitle: str | None = None, *, right: Any = None,
                 spinner_frame: int | None = None, clock: bool | str = False, **layout) -> None:
        super().__init__(**layout)
        self.clock = clock
        self.title = title
        self.subtitle = subtitle
        self.right = right
        self.spinner_frame = spinner_frame

    def build(self) -> Node:
        parts: list = []
        if self.spinner_frame is not None:
            parts += [Spinner(self.spinner_frame), Text(" ")]
        parts.append(Text((self.title, "bold $primary"), (f" · {self.subtitle}" if self.subtitle else "", "$muted"),
                          wrap=False))
        parts.append(Spacer())
        if self.right is not None:
            right = self.right
            parts.append(right if isinstance(right, Node) else Text(str(right), style="$muted", wrap=False))
        if self.clock:
            parts += [Text("  "), Clock(self.clock) if isinstance(self.clock, str) else Clock()]
        return Row(*parts)


class Footer(Component):
    """Standard footer: shortcuts on the left (only those that fit) and info on the right.

    `keys` can be an Update or (key, description) pairs. With an Update, pass `model`
    to show only the shortcuts active in that state.
    """

    __slots__ = ("gap", "keys", "model", "right")

    def __init__(self, keys, *right: Any, model: Any = None, gap: int = 2, **layout) -> None:
        super().__init__(**layout)
        self.keys = keys
        self.right = right
        self.model = model
        self.gap = gap

    def _pairs(self) -> list[tuple[str, str]]:
        keys = self.keys
        if callable(getattr(keys, "bindings", None)):  # Update
            return keys.bindings(self.model)
        return list(keys)

    def build(self) -> Node:
        extras = [r if isinstance(r, Node) else Text(str(r), style="$muted", wrap=False) for r in self.right if r]
        return Row(Help(self._pairs(), wrap=False, grow=1), *extras, gap=self.gap)
