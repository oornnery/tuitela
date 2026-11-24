"""Text fields: Input and TextArea.

Text, cursor and selection live in a `Field` in your model; the App routes the keys to the focused field and
writes it back. Events go to callbacks, `(model)` or `(model, value)`:

    Input(m.draft, placeholder="new task", on_submit=save, on_cancel=cancel)   # save(m, text)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from itertools import accumulate, groupby
from operator import itemgetter
from typing import Any

from ...core.state import Field
from ...render.buffer import Buffer
from ...render.geometry import first_shown
from ...render.node import UNSET, Rect, Widget
from ...render.style import REVERSE, Style, StyleLike
from ...render.syntax import highlight_line
from ...render.text import char_width, str_width
from ..common import SELECTED_TEXT
from .mask import SLOTS, mask_edit, slots

PLACEHOLDER = Style(fg="$muted")
CURSOR_WIDTH = 1  # cursor columns at the end of the text


CURSOR_SHAPE = "bar"  # the terminal cursor drawn over the focused field
Callback = Callable[..., Any] | None


def _cursor_cell(cell):
    return cell[:2] + (cell[2] | REVERSE,) + cell[3:]  # only swaps the flags: accepts styles with more fields


def _unpack(value: str | Field) -> tuple[str, int, tuple[int, int] | None]:
    """Accepts a Field (its text, cursor and selection) or plain text (cursor at the end)."""
    if isinstance(value, Field):
        return value.value, value.cursor, value.selection
    return value, len(value), None


def scroll_start(text: str, cursor: int, width: int) -> int:
    """First visible character so the cursor fits in `width` columns (without splitting a wide character)."""
    used = max(CURSOR_WIDTH, char_width(text[cursor])) if cursor < len(text) else CURSOR_WIDTH
    i = cursor
    while i > 0 and used + char_width(text[i - 1]) <= width:
        used += char_width(text[i - 1])
        i -= 1
    return i


def _mark(cells: list, selection: tuple[int, int] | None, start: int, chosen) -> list:
    """Swaps the style of the selected characters; `start` is where `cells` begins in the whole text."""
    if selection is None:
        return cells
    a, b = max(0, selection[0] - start), max(0, selection[1] - start)
    return cells[:a] + [chosen] * len(cells[a:b]) + cells[b:]


def _put_cells(buf: Buffer, x: int, y: int, text: str, cells: list, skip: int, clip: Rect) -> None:
    """Draws `text` with one style per character, skipping `skip` columns without splitting a wide character."""
    i = used = 0
    while i < len(text) and used < skip:
        used += char_width(text[i])
        i += 1
    if used > skip:  # half a wide character on the left edge: becomes a space
        buf.put(x, y, " ", cells[i - 1], clip)
    x += used - skip
    for cell, group in groupby(zip(text[i:], cells[i:], strict=True), key=itemgetter(1)):
        x = buf.put(x, y, "".join(ch for ch, _ in group), cell, clip)


def _put_cursor(buf: Buffer, x: int, y: int, ch: str, clip: Rect) -> None:
    """The focused field's cursor. In a real terminal the App shows the terminal's own cursor there (a blinking
    bar): the terminal blinks it at no cost and knows where input goes (IME, screen readers). Elsewhere (no App,
    headless, the Tester) the cell is drawn inverted, keeping the colors already in it (selection, syntax), and
    blinks with the App's clock; so the cursor also shows in screenshots, recordings and tests."""
    if not (0 <= x < buf.w and 0 <= y < buf.h):
        return
    ctx = buf.ctx
    if ctx is None or (not ctx.real_cursor and ctx.cursor_on):
        buf.put(x, y, ch, _cursor_cell(buf.styles[y * buf.w + x]), clip)
    if clip.contains(x, y):
        buf.cursor = (x, y, CURSOR_SHAPE)


def _guide(mask: str | None, typed: int) -> str:
    """What is left of the mask after the typed text, slots as `_`: shown dimmed after the text."""
    if mask is None:
        return ""
    return "".join("_" if ch in SLOTS else ch for ch in mask[typed:])


class _FieldWidget(Widget):
    """Input and TextArea: a `Field` (or plain text, drawn as is) and the submit/cancel/change events."""

    __slots__ = ("cursor", "placeholder", "selection", "text")
    default_focus = True  # a field drawn without an App shows its cursor

    def __init__(self, field: str | Field, placeholder: str, focused: bool | None, on: dict[str, Callback],
                 value: Any, key: Hashable | None, style: StyleLike, layout: dict) -> None:
        super().__init__(style, state=field if isinstance(field, Field) else None, focused=focused, key=key,
                         value=value, on=on, **layout)
        self.text, self.cursor, self.selection = _unpack(field)
        self.placeholder = placeholder

    def adopt(self, state: Any) -> None:
        super().adopt(state)
        if isinstance(self.state, Field):
            self.text, self.cursor, self.selection = _unpack(self.state)

    def handles(self, msg: Any) -> bool:
        name = getattr(msg, "name", None)
        if name == "enter" and "submit" in self.on and not getattr(self.state, "multiline", False):
            return True
        if name == "esc" and "cancel" in self.on:
            return True
        return self.state is not None and self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state, name = self.state, getattr(msg, "name", None)
        if name == "esc" and "cancel" in self.on:
            return state, (("cancel", state.value if state is not None else self.text),)
        if name == "enter" and "submit" in self.on and not getattr(state, "multiline", False):
            return state, (("submit", state.value if state is not None else self.text),)
        new = self._edit(state, msg)
        return new, ((("change", new.value),) if new.value != state.value else ())

    def _edit(self, state: Field, msg: Any) -> Field:
        return state.handle(msg)


class Input(_FieldWidget):
    """Single-line field. `password=True` shows • instead of the text; `prefix`/`suffix` stay
    fixed on the sides (e.g. "$ " and " .00", or an icon). Scrolls horizontally to keep the cursor visible.

        Input(m.draft, placeholder="new task", on_submit=save, on_cancel=cancel, on_change=typed)

    enter calls `on_submit(model, text)`, esc `on_cancel(model)`, each edit `on_change(model, text)`.

    `mask="(00) 00000-0000"`: `0` a digit, `a` a letter, `*` anything; the other characters are typed for you
    and skipped by the cursor, paste keeps what fits. The field holds the formatted text; `unmask(text, mask)`
    (from `tuitela.widgets.input.mask`) gives the typed characters alone.
    """

    __slots__ = ("mask", "password", "prefix", "suffix")

    def __init__(self, field: str | Field, *, placeholder: str = "", focused: bool | None = None,
                 password: bool = False, prefix: str = "", suffix: str = "", mask: str | None = None,
                 on_submit: Callback = None, on_cancel: Callback = None, on_change: Callback = None,
                 value: Any = UNSET, key: Hashable | None = None, style: StyleLike = None, **layout) -> None:
        on = {"submit": on_submit, "cancel": on_cancel, "change": on_change}
        super().__init__(field, placeholder, focused, on, value, key, style, layout)
        self.password = password
        self.prefix = prefix
        self.suffix = suffix
        if mask is not None:
            slots(mask)  # fails early on a mask with nothing to type
        self.mask = mask

    def _edit(self, state: Field, msg: Any) -> Field:
        return state.handle(msg) if self.mask is None else mask_edit(state, msg, self.mask)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:  # the field background covers the whole line, not just behind the letters
            buf.fill(Rect(rect.x, rect.y, rect.w, 1), " ", self.style.cell)
        muted = (self.style | Style(fg="$muted")).cell
        pre, suf = str_width(self.prefix), str_width(self.suffix)
        if pre:
            buf.put(rect.x, rect.y, self.prefix, muted, rect)
        if suf and rect.w > pre + suf:
            buf.put(rect.x + rect.w - suf, rect.y, self.suffix, muted, rect)
        inner = Rect(rect.x + pre, rect.y, max(0, rect.w - pre - suf), 1)
        if inner.w > 0:
            self._field(buf, inner)

    def _field(self, buf: Buffer, rect: Rect) -> None:
        cs = self.style.cell
        if not self.text and self.placeholder:
            ph = (self.style | PLACEHOLDER).cell
            buf.put(rect.x, rect.y, self.placeholder, ph, rect)
            if self.focused:
                _put_cursor(buf, rect.x, rect.y, self.placeholder[:1] or " ", rect)
            return
        shown = "•" * len(self.text) if self.password else self.text
        offset = scroll_start(shown, self.cursor, rect.w)
        cells = _mark([cs] * len(shown), self.selection, 0, (self.style | SELECTED_TEXT).cell)
        _put_cells(buf, rect.x, rect.y, shown[offset:], cells[offset:], 0, rect)
        guide = _guide(self.mask, len(shown))
        if guide:
            buf.put(rect.x + str_width(shown[offset:]), rect.y, guide, (self.style | PLACEHOLDER).cell, rect)
        if self.focused:
            ch = shown[self.cursor] if self.cursor < len(shown) else guide[:1] or " "
            _put_cursor(buf, rect.x + str_width(shown[offset : self.cursor]), rect.y, ch, rect)


class TextArea(_FieldWidget):
    """Multi-line text with a cursor (over a `Field(multiline=True)`). Scrolls to keep the cursor visible.

    `line_numbers=True` shows line numbers; `language="python"` highlights the syntax
    (see `tuitela.syntax`). Together they make a simple code editor. Each edit calls `on_change(model, text)`,
    esc `on_cancel(model)`; a multiline field keeps tab (it indents).

    `wrap=True` soft-wraps long lines at the last space that fits (the text keeps its lines; ↑/↓ still move by
    line); False (default) scrolls sideways to keep the cursor visible.
    """

    __slots__ = ("language", "line_numbers", "wrap")

    def __init__(self, field: str | Field, *, placeholder: str = "", focused: bool | None = None,
                 line_numbers: bool = False, language: str | None = None, wrap: bool = False,
                 on_change: Callback = None, on_cancel: Callback = None, value: Any = UNSET,
                 key: Hashable | None = None, style: StyleLike = None, **layout) -> None:
        on = {"change": on_change, "cancel": on_cancel}
        super().__init__(field, placeholder, focused, on, value, key, style, layout)
        self.line_numbers = line_numbers
        self.language = language
        self.wrap = wrap

    def _gutter(self, lines: int) -> int:
        return len(str(lines)) + 1 if self.line_numbers else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        lines = self.text.split("\n")
        if not self.wrap:
            return max_w, len(lines)
        width = max(1, max_w - self._gutter(len(lines)))
        return max_w, sum(len(wrap_starts(line, width)) for line in lines)

    def _line(self, line: str, start: int, last: bool) -> tuple[str, list]:
        """Text and per-character style of a line that starts at `start` in the whole text."""
        if self.language:
            cells = [(self.style | st).cell for text, st in highlight_line(line, self.language) for _ in text]
        else:
            cells = [self.style.cell] * len(line)
        sel = self.selection
        if sel and not last and sel[0] <= start + len(line) < sel[1]:
            line, cells = line + " ", cells + [self.style.cell]  # a selected line break becomes a space
        return line, _mark(cells, sel, start, (self.style | SELECTED_TEXT).cell)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        lines = self.text.split("\n")
        starts = list(accumulate((len(line) + 1 for line in lines[:-1]), initial=0))
        cur_line = self.text.count("\n", 0, self.cursor)
        cur_text, cur_col = lines[cur_line], self.cursor - starts[cur_line]
        gutter = self._gutter(len(lines))
        if not self.text and self.placeholder:
            buf.put(rect.x + gutter, rect.y, self.placeholder, (self.style | PLACEHOLDER).cell, rect)
        width = max(1, rect.w - gutter)
        if self.wrap:
            self._render_wrapped(buf, rect, lines, starts, cur_line, cur_col, gutter)
            return
        top = first_shown(cur_line, rect.h)
        skip = str_width(cur_text[: scroll_start(cur_text, cur_col, width)])
        num = (self.style | Style(fg="$muted")).cell
        for r, i in enumerate(range(top, min(len(lines), top + rect.h))):
            y = rect.y + r
            if gutter:
                buf.put(rect.x, y, str(i + 1).rjust(gutter - 1), num, rect)
            text, cells = self._line(lines[i], starts[i], i == len(lines) - 1)
            _put_cells(buf, rect.x + gutter, y, text, cells, skip, Rect(rect.x + gutter, y, rect.w - gutter, 1))
        if self.focused:
            ch = cur_text[cur_col] if cur_col < len(cur_text) else " "
            if not self.text and self.placeholder:  # as in Input: first letter of the placeholder, inverted
                ch = self.placeholder[0]
            x = rect.x + gutter + str_width(cur_text[:cur_col]) - skip
            _put_cursor(buf, x, rect.y + cur_line - top, ch, rect)

    def _render_wrapped(self, buf: Buffer, rect: Rect, lines: list[str], starts: list[int], cur_line: int,
                        cur_col: int, gutter: int) -> None:
        """Each line as rows of at most the width; the line number on its first row."""
        width = max(1, rect.w - gutter)
        rows = wrap_rows(lines, width)
        here = max(r for r, (i, a, _) in enumerate(rows) if i == cur_line and a <= cur_col)
        top = first_shown(here, rect.h)
        num = (self.style | Style(fg="$muted")).cell
        for y, (i, a, b) in enumerate(rows[top : top + rect.h], start=rect.y):
            if gutter and a == 0:
                buf.put(rect.x, y, str(i + 1).rjust(gutter - 1), num, rect)
            text, cells = self._line(lines[i], starts[i], i == len(lines) - 1)
            end = len(text) if b == len(lines[i]) else b  # the last row keeps a selected line break
            _put_cells(buf, rect.x + gutter, y, text[a:end], cells[a:end], 0, Rect(rect.x + gutter, y, width, 1))
        if self.focused:
            _, a, _ = rows[here]
            line = lines[cur_line]
            ch = line[cur_col] if cur_col < len(line) else (self.placeholder[:1] if not self.text else "") or " "
            x = rect.x + gutter + str_width(line[a:cur_col])
            _put_cursor(buf, x, rect.y + here - top, ch, rect)


def wrap_starts(line: str, width: int) -> list[int]:
    """Where each row of `line` soft-wrapped to `width` columns starts: after the last space that fits, else
    at the character that does not fit. One column stays free for the cursor at the end of a row."""
    room = max(1, width - CURSOR_WIDTH)
    starts, used, space = [0], 0, -1
    for i, ch in enumerate(line):
        w = char_width(ch)
        if used + w > room and i > starts[-1]:
            cut = space + 1 if space >= starts[-1] else i
            starts.append(cut)
            used = str_width(line[cut:i])
            space = -1
        used += w
        if ch == " ":
            space = i
    return starts


def wrap_rows(lines: list[str], width: int) -> list[tuple[int, int, int]]:
    """The rows of `lines` soft-wrapped to `width` columns: (line index, first column, end column)."""
    return [(i, a, b) for i, line in enumerate(lines) for a, b in _spans(wrap_starts(line, width), len(line))]


def _spans(starts: list[int], length: int) -> list[tuple[int, int]]:
    return list(zip(starts, [*starts[1:], length], strict=True))
