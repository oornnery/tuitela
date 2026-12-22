"""Tabs: a row of tabs (a column with `vertical=True`), closable with a × when given `on_close`, with the active
tab's page under them when given `body=`.

    Tabs(("Summary", "Notes"), m.tab, on_change=set_tab)                     # set_tab(m, index)
    Tabs(m.files, m.tab, on_change=set_tab, on_close=close_file)            # close_file(m, index)
    Tabs(LABELS, m.tab, on_change=set_tab, body=page(m), look="box")        # the active tab joined to its page
    Tabs(m.files, m.tab, on_change=set_tab, trailing=Button("+", on_click=new_file))  # after the last tab
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any, get_args

from ...core.drag import DRAGGED, DROP, DROP_BAR, Drag, drop_bar_x, drop_index
from ...core.keys import SIDE_STEPS, Click
from ...core.state import clamp
from ...layout.box import Box
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.look import defaults
from ...render.node import UNSET, Child, Node, Widget, as_node
from ...render.options import TabsLook
from ...render.style import BORDERS, LOW_BAR, LOW_LINE, Style, StyleLike, default_border, is_solid
from ...render.text import str_width

CLOSE_KEYS = ("delete", "ctrl+w")
CLOSE = "×"
MORE_LEFT, MORE_RIGHT = "‹", "›"  # at the edges of a row cut short: tabs are hidden on that side
CLOSE_GAP = " "  # between a label and its ×, so the mark does not touch a filled tab
TAB_TARGET, CLOSE_TARGET = 2, 3  # click targets: (tag, index) for a tab, (tag, "close", index) for its ×
LOOKS = get_args(TabsLook)
COLUMN_STEPS = {"up": -1, "k": -1, "down": 1, "j": 1}  # vertical tabs
BAR_ROWS = {"line": 2, "box": 3, "pill": 1}  # rows a row of tabs takes in each look
BOX_ROWS = 2  # rows the box look adds around the active tab of a column (its top and bottom borders)
LABEL_PADDING = 2  # a space on each side of a label
PILL_LEFT, PILL_RIGHT = "▐", "▌"  # half blocks in the fill color: the round ends of the active pill
BODY_GAP = 1  # columns between vertical tabs and their body; rows between pills and their body
BODY_PADDING = (0, 1)  # inside the frame of the box look
MAX_TRAILING = 40  # columns the item after the last tab may take
TRAILING_GAP = 1  # columns before it

Events = tuple[tuple[str, Any], ...]


class Tabs(Widget):
    """Tabs with the active one underlined (2 rows; with `look=`, a box or a pill).

        Tabs(("Summary", "Notes"), m.tab, on_change=set_tab)     # ←/→ (h/l) or a click: set_tab(m, index)
        Tabs(LABELS, m.tab, on_change=set_tab, body=page(m))     # the active tab's page under the tabs

    `look="box"` draws the active tab as a box open on its page (3 rows; with `body`, the page is framed by the
    same box); `look="pill"` fills it, round ends and all (1 row). Left out, the look is the library's
    (`look.tabs`, "line" unless set). `vertical=True` stacks the tabs in a column
    (↑/↓, k/j), a sidebar with the page on its right. A row wider than its area scrolls to keep the active
    tab in sight; ‹ and › mark the sides where tabs are hidden.

    With `on_close`, each tab has a × to close it: a click on the × or del (ctrl+w) on the active tab calls
    `on_close(model, index)`. `closable=True` draws the × without a callback. `solid=True` fills the active
    tab with `$primary`.

    `trailing=` is a node one row high right after the last tab (under it in a column), such as a button that opens
    a new one: `trailing=Clickable(Text("+"), on_click=new_tab)`. It takes its own clicks and stays in sight when
    the row scrolls.

    Without callbacks it only draws (with `id`, each tab is a click target `(id, index)` and each × is
    `(id, "close", index)`). With `drag=` and `id`, the dragged tab is dimmed and a bar shows where it will land
    (reorder with `tuitela.drag.reorder`); the clicks on the tabs then go to your update, where the Drag handles
    them.
    """

    __slots__ = ("active", "body", "closable", "drag", "labels", "look", "solid", "trailing", "vertical")

    def __init__(self, labels: Sequence[str], active: int = 0, *, on_change: Callable | None = None,
                 on_close: Callable | None = None, closable: bool = False, solid: bool | None = None,
                 look: TabsLook | None = None, vertical: bool = False, body: Child | None = None,
                 trailing: Child | None = None, value: Any = UNSET, key: Hashable | None = None,
                 style: StyleLike = None, drag: Drag | None = None, **layout) -> None:
        look = defaults().tabs if look is None else look
        if look not in LOOKS:
            raise ValueError(f"Tabs: unknown look {look!r} (options: {', '.join(LOOKS)})")
        super().__init__(style, key=key, value=value, on={"change": on_change, "close": on_close}, **layout)
        self.labels = labels
        self.active = active
        self.closable = closable or on_close is not None
        self.solid = is_solid(solid)
        self.drag = drag
        self.look = look
        self.vertical = vertical
        self.trailing = None if trailing is None else as_node(trailing)
        self.body = None if body is None else self._framed(as_node(body))

    def _framed(self, body: Node) -> Node:
        """The page as drawn: in the box look, inside a box the active tab opens into."""
        if self.look != "box":
            return body
        return Box(body, border=True, border_style=Style(fg="$border"), padding=BODY_PADDING)

    def _target(self) -> Hashable:
        """The tag of the click targets: this widget when it is wired, else its `id` (or None) for a `Drag`."""
        return self._tag() if self.wired() else self.id

    def _steps(self) -> dict[str, int]:
        return COLUMN_STEPS if self.vertical else SIDE_STEPS

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            t = msg.target
            mine = isinstance(t, tuple) and len(t) in (TAB_TARGET, CLOSE_TARGET) and t[0] == self._tag()
            return mine and self.drag is None  # with a Drag, the press may start a drag: the app's update decides
        name = getattr(msg, "name", None)
        return name in self._steps() or (self.closable and name in CLOSE_KEYS and bool(self.labels))

    def react(self, msg: Any) -> tuple[Any, Events]:
        last = len(self.labels) - 1
        if isinstance(msg, Click):
            t = msg.target
            if len(t) == CLOSE_TARGET:
                return None, (("close", t[2]),)
            return None, ((("change", t[1]),) if t[1] != self.active else ())
        name = getattr(msg, "name", "")
        if name in CLOSE_KEYS:
            return None, (("close", self.active),)
        new = clamp(self.active + self._steps().get(name, 0), 0, last)
        return None, ((("change", new),) if new != self.active else ())

    # ------------------------------------------------------------ geometry

    def _inset(self) -> int:
        """Cells before the first tab: the side of the box or the round end of the pill around the active one."""
        return 0 if self.look == "line" else 1

    def _tab_width(self, i: int) -> int:
        """Columns of tab `i`: its label with a space on each side, and its × when it has one."""
        close = len(CLOSE_GAP + CLOSE) + 1 if self.closable else 0
        return str_width(self.labels[i]) + LABEL_PADDING + close

    def _cell(self) -> int:
        """Columns of every tab in a column: the widest (or the trailing item, when wider)."""
        return max(self._reserved(), *(self._tab_width(i) for i in range(len(self.labels))), 0)

    def _reserved(self) -> int:
        """Columns of the trailing item, with the space before it."""
        return 0 if self.trailing is None else TRAILING_GAP + self.trailing.measure(MAX_TRAILING)[0]

    def _bar(self) -> tuple[int, int]:
        """(width, height) of the tabs alone."""
        count, inset = len(self.labels), self._inset()
        if self.vertical:  # a line (or the box's side) on the right; the pill's round end in its place
            rows = count + (BOX_ROWS if self.look == "box" else 0) + (self.trailing is not None)
            return inset + self._cell() + 1, rows
        width = sum(self._tab_width(i) for i in range(count)) + max(0, count - 1)
        return 2 * inset + width + self._reserved(), BAR_ROWS[self.look]

    def _body_offset(self, bar: int) -> int:
        """Where the page starts, `bar` being the depth of the tabs: on the box's last line, else after them."""
        if self.look == "box":
            return bar - 1
        return bar + (BODY_GAP if self.vertical or self.look == "pill" else 0)

    def _stop(self, first: int, x: int, right: int) -> int:
        """One past the last tab from `first` that fits before column `right`, leaving a column for a ›."""
        count, stop = len(self.labels), first
        for i in range(first, count):
            end = x + self._tab_width(i)
            if end > (right if i == count - 1 else right - 1):
                break
            x, stop = end + 1, i + 1
        return stop

    def _row_layout(self, width: int) -> tuple[int, int, int]:
        """(first visible tab, one past the last, columns before the first) of a row `width` columns wide: the
        fewest tabs hidden on the left that leave the active one in sight."""
        count, inset = len(self.labels), self._inset()
        if self._bar()[0] <= width or not 0 <= self.active < count:
            return 0, count, inset
        width -= self._reserved()
        for first in range(self.active + 1):
            lead = inset + (1 if first else 0)
            stop = self._stop(first, lead, width - inset)
            if stop > self.active:
                return first, stop, lead
        return self.active, self.active + 1, inset + (1 if self.active else 0)

    def _active_at(self, rect: Rect) -> tuple[int, int] | None:
        """Where the active tab is drawn: (first column, column after it), or (row, row) in a column."""
        if not 0 <= self.active < len(self.labels):
            return None
        if self.vertical:
            row = rect.y + self.active + (1 if self.look == "box" else 0)
            return row, row
        first, _, lead = self._row_layout(rect.w)
        x = rect.x + lead + sum(self._tab_width(i) + 1 for i in range(first, self.active))
        return x, x + self._tab_width(self.active)

    def _measure(self, max_w: int) -> tuple[int, int]:
        w, h = self._bar()
        if self.body is None:
            return min(max_w, w), h
        if self.vertical:
            at = self._body_offset(w)
            body_w, body_h = self.body.measure(max(0, max_w - at))
            return min(max_w, at + body_w), max(h, body_h)
        body_w, body_h = self.body.measure(max_w)
        return min(max_w, max(w, body_w)), self._body_offset(h) + body_h

    # ------------------------------------------------------------ drawing

    def render(self, buf: Buffer, rect: Rect) -> None:
        if self.body is None or rect.w <= 0 or rect.h <= 0:
            super().render(buf, rect)
            return
        w, h = self._bar()
        if self.vertical:
            at = min(self._body_offset(w), rect.w)
            bar, page = Rect(rect.x, rect.y, min(w, rect.w), rect.h), Rect(rect.x + at, rect.y, rect.w - at, rect.h)
        else:
            at = min(self._body_offset(h), rect.h)
            bar, page = Rect(rect.x, rect.y, rect.w, at), Rect(rect.x, rect.y + at, rect.w, rect.h - at)
        super().render(buf, bar)  # the tabs take the focus and the clicks on themselves only, not on the page
        self.body.render(buf, page)
        if self.look == "box":
            self._join(buf, rect, page)

    def _looks(self) -> tuple:
        lit = Style(fg="$bg", bg="$primary") if self.solid or self.look == "pill" else Style(fg="$primary")
        on = (self.style | lit | Style(bold=True)).cell  # the focus shows on the bar under the tab, not as an underline
        off = (self.style | Style(fg="$muted")).cell
        return on, off

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.vertical:
            self._render_column(buf, rect)
        else:
            self._render_row(buf, rect)

    def _render_row(self, buf: Buffer, rect: Rect) -> None:
        on, off = self._looks()
        y = rect.y + (1 if self.look == "box" else 0)  # the box's top border is above the labels
        if self.look != "pill" and y + 1 < rect.y + rect.h:
            line = LOW_LINE if self.look == "line" else BORDERS[default_border()][4]
            buf.put(rect.x, y + 1, line * rect.w, self._border(), rect)
        first, stop, lead = self._row_layout(rect.w)
        area = Rect(rect.x, rect.y, max(0, rect.w - self._reserved()), rect.h)  # the tabs, without the trailing item
        x = rect.x + lead
        tag = self._target()
        dragged, target = drop_index(self.drag, self.id)
        for i in range(first, stop):
            look = (self.style | DRAGGED).cell if i == dragged else on if i == self.active else off
            x = self._tab(buf, area, i, (x, y), look, tag, target if i != dragged else None) + 1
        self._mark_more(buf, area, y, (first, stop), off)
        span = self._active_at(rect)
        if span is not None:
            self._mark_row(buf, area, span, y)
        end = area.x + area.w
        after = x - 1 + self._inset()  # past the last tab and the side of the box or the round end of the pill
        self._draw_trailing(buf, rect, min(after, end) if stop == len(self.labels) else end, y)

    def _draw_trailing(self, buf: Buffer, rect: Rect, x: int, y: int) -> None:
        """The trailing item on row `y`, a space after column `x`; nothing where no room is left."""
        if self.trailing is not None and y < rect.y + rect.h:
            width = min(self._reserved(), rect.x + rect.w - x) - TRAILING_GAP
            self.trailing.render(buf, Rect(x + TRAILING_GAP, y, width, 1))

    def _mark_more(self, buf: Buffer, rect: Rect, y: int, shown: tuple[int, int], look: Any) -> None:
        """‹ and › at the ends of a row with tabs hidden on that side."""
        if shown[0]:
            buf.put(rect.x, y, MORE_LEFT, look, rect)
        if shown[1] < len(self.labels):
            buf.put(rect.x + rect.w - 1, y, MORE_RIGHT, look, rect)

    def _render_column(self, buf: Buffer, rect: Rect) -> None:
        on, off = self._looks()
        x, side = rect.x + self._inset(), rect.x + self._inset() + self._cell()
        if self.look != "pill":
            for y in range(rect.y, rect.y + rect.h):
                buf.put(side, y, BORDERS[default_border()][5], self._border(), rect)
        tag = self._target()
        dragged = drop_index(self.drag, self.id)[0]
        y = rect.y
        for i in range(len(self.labels)):
            look = (self.style | DRAGGED).cell if i == dragged else on if i == self.active else off
            boxed = self.look == "box" and i == self.active
            self._tab(buf, rect, i, (x, y + boxed), look, tag, None, self._cell())
            y += 1 + (BOX_ROWS if boxed else 0)
        self._draw_trailing(buf, rect, x, y)
        span = self._active_at(rect)
        if span is not None:
            self._mark_column(buf, rect, span[0], side)

    def _border(self) -> Any:
        return (self.style | Style(fg="$border")).cell

    def _tab(self, buf: Buffer, rect: Rect, i: int, at: tuple[int, int], look: Any, tag: Hashable,
             target: int | None, width: int = 0) -> int:
        """Draw tab `i` at `at` (its label, padded to `width`, its × and where a dragged tab would land) and
        register its click targets; returns the column after it."""
        x, y = at
        close_w = len(CLOSE_GAP + CLOSE) + 1 if self.closable else 0
        text = f" {self.labels[i]} "
        text += " " * max(0, width - close_w - str_width(text))
        end = buf.put(x, y, text, look, rect)
        close = end
        if self.closable:
            filled = self.look == "pill" and i == self.active
            mark = look if filled else (self.style | Style(fg="$muted")).cell
            gap = buf.put(end, y, CLOSE_GAP, look if filled else self.style.cell, rect)
            close = buf.put(gap, y, f"{CLOSE} ", mark, rect)
        if i == target:
            buf.put(drop_bar_x(x, close, drop_index(self.drag, self.id)[0], i), y, DROP_BAR, DROP.cell, rect)
        if tag is not None:
            rows = min(BAR_ROWS["line"], rect.h) if self.look == "line" and not self.vertical else 1
            buf.regions.append(((tag, i), Rect(x, y, end - x, rows)))
            if self.closable:
                buf.regions.append(((tag, "close", i), Rect(end, y, close - end, 1)))
        return close

    def _mark_row(self, buf: Buffer, rect: Rect, span: tuple[int, int], y: int) -> None:
        """The active tab of a row: a bar under it (line), a box around it (box) or its round ends (pill)."""
        start, end = span
        lit = (self.style | Style(fg="$primary", bold=True)).cell
        if self.look == "line":
            if y + 1 < rect.y + rect.h:  # a thicker bar under the active tab, lit while the tabs have the focus
                bar = lit if self.focused and self.wired() else (self.style | Style(fg="$muted", bold=True)).cell
                buf.put(start, y + 1, LOW_BAR * (end - start), bar, rect)
        elif self.look == "pill":
            ends = (self.style | Style(fg="$primary")).cell
            buf.put(start - 1, y, PILL_LEFT, ends, rect)
            buf.put(end, y, PILL_RIGHT, ends, rect)
        else:
            tl, tr, bl, br, hz, vt = BORDERS[default_border()]
            border = self._border()
            buf.put(start - 1, y - 1, tl + hz * (end - start) + tr, border, rect)
            buf.put(start - 1, y, vt, border, rect)
            buf.put(end, y, vt, border, rect)
            if y + 1 < rect.y + rect.h:
                buf.put(start - 1, y + 1, br + " " * (end - start) + bl, border, rect)

    def _mark_column(self, buf: Buffer, rect: Rect, row: int, side: int) -> None:
        """The active tab of a column: a heavy line beside it (line), a box around it (box) or its ends (pill)."""
        if self.look == "line":
            buf.put(side, row, "┃", (self.style | Style(fg="$primary", bold=True)).cell, rect)
        elif self.look == "pill":
            ends = (self.style | Style(fg="$primary")).cell
            buf.put(rect.x, row, PILL_LEFT, ends, rect)
            buf.put(side, row, PILL_RIGHT, ends, rect)
        else:
            tl, tr, bl, br, hz, vt = BORDERS[default_border()]
            border, inner = self._border(), hz * (side - rect.x - 1)
            buf.put(rect.x, row - 1, tl + inner + br, border, rect)
            buf.put(rect.x, row, vt, border, rect)
            buf.put(side, row, " ", border, rect)
            buf.put(rect.x, row + 1, bl + inner + tr, border, rect)

    def _join(self, buf: Buffer, rect: Rect, page: Rect) -> None:
        """Open the page's box where the active tab meets it, so the two read as one shape."""
        span = self._active_at(rect)
        if span is None or page.w <= 0 or page.h <= 0:
            return
        _, tr, bl, br, hz, vt = BORDERS[default_border()]
        border = self._border()
        if self.vertical:
            row = span[0]
            buf.put(page.x, row - 1, hz if row - 1 == page.y else br, border, rect)
            buf.put(page.x, row, " ", border, rect)
            buf.put(page.x, row + 1, hz if row + 1 == page.y + page.h - 1 else tr, border, rect)
            return
        start, end = span
        left = vt if start - 1 == page.x else br
        right = vt if end == page.x + page.w - 1 else bl
        buf.put(start - 1, page.y, left + " " * (end - start) + right, border, rect)
