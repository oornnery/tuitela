"""Text fields: Input and TextArea.

Text, cursor and selection live in a `Field` in your model; the App routes the keys to the focused field and
writes it back. Events go to callbacks, `(model)` or `(model, value)`:

    Input(m.draft, placeholder="new task", on_submit=save, on_cancel=cancel)   # save(m, text)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from functools import lru_cache
from itertools import accumulate, groupby
from operator import itemgetter
from typing import Any, get_args

from ...core.state import Field, Lines, lines_of
from ...layout.box import Box
from ...render.buffer import Buffer
from ...render.geometry import first_shown
from ...render.look import defaults
from ...render.node import UNSET, Rect, Widget
from ...render.options import InputLook
from ...render.style import LOW_LINE, REVERSE, Style, StyleLike, as_style
from ...render.syntax import highlight_line
from ...render.text import char_width, str_width
from ..common import SELECTED_TEXT
from .mask import SLOTS, mask_edit, slots

PLACEHOLDER = Style(fg="$muted")
CURSOR_WIDTH = 1  # cursor columns at the end of the text
MEASURED_WRAP = 1 << 16  # longer texts measure one row per line when wrapping (counting wrapped rows costs too much)


CURSOR_SHAPE = "bar"  # the terminal cursor drawn over the focused field
LOOKS = get_args(InputLook)
LOOK_ROWS = {"plain": 1, "box": 3, "underline": 2, "filled": 1}  # rows an Input takes in each look
BOX_INSET = (1, 2, 1, 2)  # the border and a space on each side
FILLED = Style(bg="$surface")
LEAVE_HINT = ("⇧tab", "leave")  # a TextArea takes tab, so the footer shows the key that always leaves it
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
    i = used = min(skip, len(text)) if text.isascii() else 0  # one column per character: no need to count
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
    multiline = False  # TextArea: its Field edits as multiline (enter, tab, pasted lines), however it was built

    def __init__(self, field: str | Field, placeholder: str, on: dict[str, Callback],
                 value: Any, key: Hashable | None, style: StyleLike, layout: dict) -> None:
        super().__init__(style, state=field if isinstance(field, Field) else None, key=key,
                         value=value, on=on, **layout)
        self.text, self.cursor, self.selection = _unpack(field)
        self.placeholder = placeholder

    def adopt(self, state: Any) -> None:
        super().adopt(state)
        if isinstance(self.state, Field):
            self.text, self.cursor, self.selection = _unpack(self.state)

    def _current(self) -> Any:
        """The state the keys apply to: a TextArea's Field always edits as multiline."""
        state = self.state
        if self.multiline and isinstance(state, Field) and not state.multiline:
            return state.set(multiline=True)
        return state

    def handles(self, msg: Any) -> bool:
        name, state = getattr(msg, "name", None), self._current()
        if name == "enter" and "submit" in self.on and not getattr(state, "multiline", False):
            return True
        if name == "esc" and "cancel" in self.on:
            return True
        return state is not None and state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state, name = self._current(), getattr(msg, "name", None)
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

    `look` draws the field in another way: "plain" (the default: the text alone), "box" (its own border, with
    `label` as the title; the other looks write it before the text, muted), "underline" (a line under the text)
    or "filled" (a `$surface` block). The border and the line are `$primary` while the field has the focus.
    Left out, the look is the library's (`look.input`).

        Input(m.cmd, look="box", label="Shell")     Input(m.name, look="underline")
    """

    __slots__ = ("label", "look", "mask", "password", "prefix", "suffix")

    def __init__(self, field: str | Field, *, placeholder: str = "",
                 password: bool = False, prefix: str = "", suffix: str = "", mask: str | None = None,
                 look: InputLook | None = None, label: str = "",
                 on_submit: Callback = None, on_cancel: Callback = None, on_change: Callback = None,
                 value: Any = UNSET, key: Hashable | None = None, style: StyleLike = None, **layout) -> None:
        look = defaults().input if look is None else look
        if look not in LOOKS:
            raise ValueError(f"Input: unknown look {look!r} (options: {', '.join(LOOKS)})")
        on = {"submit": on_submit, "cancel": on_cancel, "change": on_change}
        super().__init__(field, placeholder, on, value, key, FILLED | as_style(style) if look == "filled" else style,
                         layout)
        self.look = look
        self.label = label
        self.password = password
        self.prefix = prefix
        self.suffix = suffix
        if mask is not None:
            slots(mask)  # fails early on a mask with nothing to type
        self.mask = mask

    def _edit(self, state: Field, msg: Any) -> Field:
        return state.handle(msg) if self.mask is None else mask_edit(state, msg, self.mask)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, LOOK_ROWS[self.look]

    def _frame(self, buf: Buffer, rect: Rect) -> Rect:
        """Draws the border or the line of the look; the rect left for the text."""
        color = Style(fg="$primary" if self.focused else "$border")
        if self.look == "box":
            Box(border=True, border_style=color, title=self.label, style=self.style).render(buf, rect)
            return rect.inset(*BOX_INSET)
        if self.look == "underline" and rect.h > 1:
            buf.put(rect.x, rect.y + 1, LOW_LINE * rect.w, (self.style | color).cell, rect)
        return rect

    def _render(self, buf: Buffer, rect: Rect) -> None:
        rect = self._frame(buf, rect)
        if rect.w <= 0 or rect.h <= 0:
            return
        if self.style.bg is not None:  # the field background covers the whole line, not just behind the letters
            buf.fill(Rect(rect.x, rect.y, rect.w, 1), " ", self.style.cell)
        muted = (self.style | Style(fg="$muted")).cell
        lead = self.prefix if self.look == "box" or not self.label else f"{self.label} {self.prefix}"  # box titles it
        pre, suf = str_width(lead), str_width(self.suffix)
        if pre:
            buf.put(rect.x, rect.y, lead, muted, rect)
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
        end = _columns_end(shown, offset, rect.w)  # only the characters that fit are styled and drawn
        cells = _mark([cs] * (end - offset), self.selection, offset, (self.style | SELECTED_TEXT).cell)
        _put_cells(buf, rect.x, rect.y, shown[offset:end], cells, 0, rect)
        guide = _guide(self.mask, len(shown))
        if guide:
            buf.put(rect.x + str_width(shown[offset:]), rect.y, guide, (self.style | PLACEHOLDER).cell, rect)
        if self.focused:
            ch = shown[self.cursor] if self.cursor < len(shown) else guide[:1] or " "
            _put_cursor(buf, rect.x + str_width(shown[offset : self.cursor]), rect.y, ch, rect)


class TextArea(_FieldWidget):
    """Multi-line text with a cursor, over a `Field` (it edits as multiline). Scrolls to keep the cursor visible.

    `line_numbers=True` shows line numbers; `language="python"` highlights the syntax
    (see `tuitela.syntax`). Together they make a simple code editor. Each edit calls `on_change(model, text)`,
    esc `on_cancel(model)`. Tab indents instead of moving the focus; shift+tab always leaves the text area for
    the previous widget, and `Footer()` shows it while the text area has the focus.

    `wrap=True` soft-wraps long lines at the last space that fits (the text keeps its lines; ↑/↓ still move by
    line); False (default) scrolls sideways to keep the cursor visible.
    """

    __slots__ = ("language", "line_numbers", "wrap")
    multiline = True  # the App gives it tab (it indents); shift+tab still moves the focus

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        return (*super().hints, LEAVE_HINT)

    def __init__(self, field: str | Field, *, placeholder: str = "",
                 line_numbers: bool = False, language: str | None = None, wrap: bool = False,
                 on_change: Callback = None, on_cancel: Callback = None, value: Any = UNSET,
                 key: Hashable | None = None, style: StyleLike = None, **layout) -> None:
        on = {"change": on_change, "cancel": on_cancel}
        super().__init__(field, placeholder, on, value, key, style, layout)
        self.line_numbers = line_numbers
        self.language = language
        self.wrap = wrap

    def _gutter(self, lines: int) -> int:
        return len(str(lines)) + 1 if self.line_numbers else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        count = lines_of(self.text).count
        if not self.wrap or len(self.text) > MEASURED_WRAP:  # shortcut: a huge text is taller than any screen
            return max_w, count
        width = max(1, max_w - self._gutter(count))
        return max_w, sum(len(wrap_starts(line, width)) for line in self.text.split("\n"))

    def _line(self, line: str, start: int, last: bool, end: int, begin: int = 0) -> tuple[str, list]:
        """Text and per-character style of characters `begin` to `end` of a line that starts at `start` in the whole
        text (a long line is styled only as far as it shows)."""
        cells = self._cells(line, end, begin)
        sel = self.selection
        if end < len(line):
            line = line[begin:end]
        elif sel and not last and sel[0] <= start + len(line) < sel[1]:
            line, cells = line[begin:] + " ", cells + [self.style.cell]  # a selected line break becomes a space
        else:
            line = line[begin:]
        return line, _mark(cells, sel, start + begin, (self.style | SELECTED_TEXT).cell)

    def _cells(self, line: str, end: int, begin: int = 0) -> list:
        """The style of the characters `begin` to `end` of a line."""
        if not self.language:
            return [self.style.cell] * max(0, min(end, len(line)) - begin)
        cells: list = []  # shortcut: a highlighted row styles the line up to its end, wide for a row far in a huge line
        for text, st in highlight_line(line, self.language):
            if len(cells) >= end:
                break
            cells += [(self.style | st).cell] * len(text)
        return cells[begin:end]

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        index = lines_of(self.text)  # only the lines on screen are read, not the whole text
        cur_line = index.line_of(self.cursor)
        cur_col = self.cursor - index.start(cur_line)
        gutter = self._gutter(index.count)
        if not self.text and self.placeholder:
            buf.put(rect.x + gutter, rect.y, self.placeholder, (self.style | PLACEHOLDER).cell, rect)
        width = max(1, rect.w - gutter)
        if self.wrap:
            self._render_wrapped(buf, rect, index, cur_line, cur_col, gutter)
            return
        top = first_shown(cur_line, rect.h)
        lines, starts = _window(index, top, top + rect.h)
        cur_text = lines[cur_line - top]
        skip = str_width(cur_text[: scroll_start(cur_text, cur_col, width)])
        num = (self.style | Style(fg="$muted")).cell
        for r, (line, start) in enumerate(zip(lines, starts, strict=True)):
            y, i = rect.y + r, top + r
            if gutter:
                buf.put(rect.x, y, str(i + 1).rjust(gutter - 1), num, rect)
            text, cells = self._line(line, start, i == index.count - 1, _columns_end(line, 0, skip + width))
            _put_cells(buf, rect.x + gutter, y, text, cells, skip, Rect(rect.x + gutter, y, rect.w - gutter, 1))
        if self.focused:
            ch = cur_text[cur_col] if cur_col < len(cur_text) else " "
            if not self.text and self.placeholder:  # as in Input: first letter of the placeholder, inverted
                ch = self.placeholder[0]
            x = rect.x + gutter + str_width(cur_text[:cur_col]) - skip
            _put_cursor(buf, x, rect.y + cur_line - top, ch, rect)

    def _render_wrapped(self, buf: Buffer, rect: Rect, index: Lines, cur_line: int, cur_col: int,
                        gutter: int) -> None:
        """Each line as rows of at most the width; the line number on its first row. Only the lines that can be on
        screen with the cursor's row are wrapped: the rows above it, or the first rows of the text.
        A line is wrapped whole (`wrap_starts`, cached by line and width, a quick scan for ASCII) but styled only on
        the rows that show. shortcut: an edit of a huge line wraps it again, its length per edit."""
        width = max(1, rect.w - gutter)
        first = max(0, cur_line - rect.h + 1)  # every line takes a row at least
        lines, starts = _window(index, first, cur_line + rect.h)
        rows = wrap_rows(lines, width)
        here = max(r for r, (i, a, _) in enumerate(rows) if i == cur_line - first and a <= cur_col)
        top = first_shown(here, rect.h)
        num = (self.style | Style(fg="$muted")).cell
        for y, (i, a, b) in enumerate(rows[top : top + rect.h], start=rect.y):
            if gutter and a == 0:
                buf.put(rect.x, y, str(first + i + 1).rjust(gutter - 1), num, rect)
            text, cells = self._line(lines[i], starts[i], first + i == index.count - 1, b, a)
            _put_cells(buf, rect.x + gutter, y, text, cells, 0, Rect(rect.x + gutter, y, width, 1))
        if self.focused:
            _, a, _ = rows[here]
            line = lines[cur_line - first]
            ch = line[cur_col] if cur_col < len(line) else (self.placeholder[:1] if not self.text else "") or " "
            x = rect.x + gutter + str_width(line[a:cur_col])
            _put_cursor(buf, x, rect.y + here - top, ch, rect)


@lru_cache(maxsize=4096)
def wrap_starts(line: str, width: int) -> tuple[int, ...]:
    """Where each row of `line` soft-wrapped to `width` columns starts: after the last space that fits, else
    at the character that does not fit. One column stays free for the cursor at the end of a row."""
    room = max(1, width - CURSOR_WIDTH)
    if line.isascii():  # one column each: jump from row to row instead of looking at every character
        return _ascii_starts(line, room)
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
    return tuple(starts)


def _ascii_starts(line: str, room: int) -> tuple[int, ...]:
    starts = [0]
    while starts[-1] + room < len(line):
        edge = starts[-1] + room  # the first character that does not fit
        space = line.rfind(" ", starts[-1], edge)
        starts.append(space + 1 if space >= 0 else edge)
    return tuple(starts)


def wrap_rows(lines: list[str], width: int) -> list[tuple[int, int, int]]:
    """The rows of `lines` soft-wrapped to `width` columns: (line index, first column, end column)."""
    return [(i, a, b) for i, line in enumerate(lines) for a, b in _spans(wrap_starts(line, width), len(line))]


def _spans(starts: tuple[int, ...], length: int) -> list[tuple[int, int]]:
    return list(zip(starts, [*starts[1:], length], strict=True))


def _window(index: Lines, first: int, end: int) -> tuple[list[str], list[int]]:
    """Lines `first` to `end - 1` of the text and where each starts in it."""
    lines = index.window(first, end)
    return lines, list(accumulate((len(line) + 1 for line in lines[:-1]), initial=index.start(first)))


def _columns_end(text: str, start: int, columns: int) -> int:
    """Where the characters of `text` from `start` that fill `columns` columns end (with the zero-width ones that
    follow them): the part of a long line that can show."""
    if text.isascii():
        return min(len(text), start + columns)
    i, used = start, 0
    while i < len(text) and used < columns:
        used += char_width(text[i])
        i += 1
    while i < len(text) and char_width(text[i]) == 0:
        i += 1
    return i
