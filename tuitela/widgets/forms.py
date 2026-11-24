"""Form fields: Input, TextArea, Checkbox, Switch and Button.

Text, cursor and selection live in a `Field` in your model; `Field.handle(key)` applies the keys.
"""

from __future__ import annotations

from itertools import accumulate, groupby

from ..core.state import Field
from ..layout.box import Box
from ..layout.stack import col, row, spacer
from ..render.buffer import Buffer
from ..render.node import Component, Node, Rect, Text
from ..render.style import REVERSE, Style, StyleLike
from ..render.syntax import highlight_line
from ..render.text import char_width, str_width

PLACEHOLDER = Style(fg="$muted")
SELECTED = Style(fg="$bg", bg="$primary")  # selected span
CURSOR_WIDTH = 1  # cursor columns at the end of the text


CURSOR_SHAPE = "bar"  # the terminal cursor drawn over the focused field


def _cursor_cell(cell):
    return cell[:2] + (cell[2] | REVERSE,) + cell[3:]  # only swaps the flags: accepts styles with more fields


def _unpack(value: str | Field, cursor: int | None, selection: tuple[int, int] | None):
    """Accepts a Field (its text, cursor and selection) or plain text."""
    if isinstance(value, Field):
        cursor = value.cursor if cursor is None else cursor
        selection = value.selection if selection is None else selection
        value = value.value
    return value, len(value) if cursor is None else cursor, selection


def _scroll(text: str, cursor: int, width: int) -> int:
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
    for cell, group in groupby(zip(text[i:], cells[i:], strict=True), key=lambda pair: pair[1]):
        x = buf.put(x, y, "".join(ch for ch, _ in group), cell, clip)


def _put_cursor(buf: Buffer, x: int, y: int, ch: str, clip: Rect) -> None:
    """Inverts the cursor cell keeping the colors already in it (selection, syntax), and puts the
    terminal's own cursor there as a bar: it blinks and tells the terminal where input goes (IME, screen
    readers). The inverted cell stays, so the cursor also shows in screenshots, recordings and tests."""
    if 0 <= x < buf.w and 0 <= y < buf.h:
        buf.put(x, y, ch, _cursor_cell(buf.styles[y * buf.w + x]), clip)
        _real_cursor(buf, x, y, clip)


def _real_cursor(buf: Buffer, x: int, y: int, clip: Rect) -> None:
    if clip.x <= x < clip.x + clip.w and clip.y <= y < clip.y + clip.h:
        buf.cursor = (x, y, CURSOR_SHAPE)


class Input(Node):
    """Single-line field. `password=True` shows • instead of the text; `prefix`/`suffix` stay
    fixed on the sides (e.g. "$ " and " .00", or an icon). Scrolls horizontally to keep the cursor visible."""

    __slots__ = ("cursor", "focused", "password", "placeholder", "prefix", "selection", "suffix", "value")

    def __init__(self, value: str | Field, cursor: int | None = None, placeholder: str = "", *, focused: bool = True,
                 password: bool = False, prefix: str = "", suffix: str = "",
                 selection: tuple[int, int] | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.value, self.cursor, self.selection = _unpack(value, cursor, selection)
        self.placeholder = placeholder
        self.focused = focused
        self.password = password
        self.prefix = prefix
        self.suffix = suffix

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
        if not self.value and self.placeholder:
            ph = (self.style | PLACEHOLDER).cell
            buf.put(rect.x, rect.y, self.placeholder, ph, rect)
            if self.focused:
                buf.put(rect.x, rect.y, self.placeholder[:1] or " ", _cursor_cell(ph), rect)
                _real_cursor(buf, rect.x, rect.y, rect)
            return
        shown = "•" * len(self.value) if self.password else self.value
        offset = _scroll(shown, self.cursor, rect.w)
        cells = _mark([cs] * len(shown), self.selection, 0, (self.style | SELECTED).cell)
        _put_cells(buf, rect.x, rect.y, shown[offset:], cells[offset:], 0, rect)
        if self.focused:
            ch = shown[self.cursor] if self.cursor < len(shown) else " "
            _put_cursor(buf, rect.x + str_width(shown[offset : self.cursor]), rect.y, ch, rect)


class TextArea(Node):
    """Multi-line text with a cursor. Scrolls to keep the cursor visible.

    `line_numbers=True` shows line numbers; `language="python"` highlights the syntax
    (see `tuitela.syntax`). Together they make a simple code editor.
    """

    __slots__ = ("cursor", "focused", "language", "line_numbers", "placeholder", "selection", "value")

    def __init__(self, value: str | Field, cursor: int | None = None, placeholder: str = "", *, focused: bool = True,
                 line_numbers: bool = False, language: str | None = None,
                 selection: tuple[int, int] | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.value, self.cursor, self.selection = _unpack(value, cursor, selection)
        self.placeholder = placeholder
        self.focused = focused
        self.line_numbers = line_numbers
        self.language = language

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, max(1, self.value.count("\n") + 1)

    def _line(self, line: str, start: int, last: bool) -> tuple[str, list]:
        """Text and per-character style of a line that starts at `start` in the whole text."""
        if self.language:
            cells = [(self.style | st).cell for text, st in highlight_line(line, self.language) for _ in text]
        else:
            cells = [self.style.cell] * len(line)
        sel = self.selection
        if sel and not last and sel[0] <= start + len(line) < sel[1]:
            line, cells = line + " ", cells + [self.style.cell]  # a selected line break becomes a space
        return line, _mark(cells, sel, start, (self.style | SELECTED).cell)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        lines = self.value.split("\n")
        starts = list(accumulate((len(line) + 1 for line in lines[:-1]), initial=0))
        cur_line = self.value.count("\n", 0, self.cursor)
        cur_text, cur_col = lines[cur_line], self.cursor - starts[cur_line]
        gutter = len(str(len(lines))) + 1 if self.line_numbers else 0
        if not self.value and self.placeholder:
            buf.put(rect.x + gutter, rect.y, self.placeholder, (self.style | PLACEHOLDER).cell, rect)
        width = max(1, rect.w - gutter)
        top = max(0, cur_line - rect.h + 1)
        skip = str_width(cur_text[: _scroll(cur_text, cur_col, width)])
        num = (self.style | Style(fg="$muted")).cell
        for r, i in enumerate(range(top, min(len(lines), top + rect.h))):
            y = rect.y + r
            if gutter:
                buf.put(rect.x, y, str(i + 1).rjust(gutter - 1), num, rect)
            text, cells = self._line(lines[i], starts[i], i == len(lines) - 1)
            _put_cells(buf, rect.x + gutter, y, text, cells, skip, Rect(rect.x + gutter, y, rect.w - gutter, 1))
        if self.focused:
            ch = cur_text[cur_col] if cur_col < len(cur_text) else " "
            if not self.value and self.placeholder:  # as in Input: first letter of the placeholder, inverted
                ch = self.placeholder[0]
            x = rect.x + gutter + str_width(cur_text[:cur_col]) - skip
            _put_cursor(buf, x, rect.y + cur_line - top, ch, rect)


class _Toggle(Node):
    __slots__ = ("focused", "label", "on")

    def __init__(self, label: str, on: bool, focused: bool, style: StyleLike, layout: dict) -> None:
        super().__init__(style, **layout)
        self.label = label
        self.on = on
        self.focused = focused

    def _mark(self) -> tuple[str, StyleLike]:
        raise NotImplementedError

    def _measure(self, max_w: int) -> tuple[int, int]:
        mark, _ = self._mark()
        return str_width(mark) + (1 + str_width(self.label) if self.label else 0), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        mark, mark_style = self._mark()
        x = buf.put(rect.x, rect.y, mark, (self.style | mark_style).cell, rect)
        if self.label:
            label = self.style | (Style(fg="$primary", bold=True) if self.focused else Style())
            buf.put(x + 1, rect.y, self.label, label.cell, rect)


class Checkbox(_Toggle):
    """[✓] label"""

    __slots__ = ()

    def __init__(self, label: str = "", checked: bool = False, *, focused: bool = False,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(label, checked, focused, style, layout)

    def _mark(self):
        return ("[✓]", "bold $success") if self.on else ("[ ]", "$muted")


class Switch(_Toggle):
    """━━● label"""

    __slots__ = ()

    def __init__(self, on: bool = False, label: str = "", *, focused: bool = False,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(label, on, focused, style, layout)

    def _mark(self):
        return ("━━●", "bold $success") if self.on else ("●━━", "$muted")


class Button(Node):
    """Button. variant: "primary", "default", "success", "warning" or "error".

    Only the focused button is filled; without focus it is text in the variant color between
    brackets, so two buttons never look selected at once.
    """

    __slots__ = ("focused", "label", "variant")

    def __init__(self, label: str, *, focused: bool = False, variant: str = "default",
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.label = label
        self.focused = focused
        self.variant = variant

    def _measure(self, max_w: int) -> tuple[int, int]:
        return str_width(self.label) + 4, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        color = "$fg" if self.variant == "default" else f"${self.variant}"
        line = Rect(rect.x, rect.y, rect.w, 1)
        free = rect.w - str_width(self.label)
        x = rect.x + max(0, free // 2)
        if self.focused:
            fill = "$primary" if self.variant == "default" else color
            st = self.style | Style(fg="$bg", bg=fill, bold=True)
            buf.fill(line, " ", st.cell)
            buf.put(x, rect.y, self.label, st.cell, line)
            return
        st = self.style | Style(fg=color)
        edge = (self.style | Style(fg="$muted")).cell
        buf.put(rect.x, rect.y, "[", edge, line)
        buf.put(rect.x + rect.w - 1, rect.y, "]", edge, line)
        buf.put(x, rect.y, self.label, st.cell, line)


class FormField(Component):
    """Full form field: label, box (border changes with focus or error), hint/error and counter.

        FormField("E-mail", Input(m.email), hint="we never share it", error=m.error, focused=True,
                  required=True, counter=(len(m.email.value), 60))
    """

    __slots__ = ("counter", "error", "focused", "hint", "label", "required", "widget")

    def __init__(self, label: str, widget: Node, *, hint: str | None = None, error: str | None = None,
                 focused: bool = False, required: bool = False, counter: tuple[int, int] | None = None,
                 **layout) -> None:
        super().__init__(**layout)
        self.label = label
        self.widget = widget
        self.hint = hint
        self.error = error
        self.focused = focused
        self.required = required
        self.counter = counter

    def build(self) -> Node:
        color = "$error" if self.error else "$primary" if self.focused else "$border"
        label = Text((self.label, "bold" if self.focused else "$fg"), (" *" if self.required else "", "$error"))
        top = [label, spacer()]
        if self.counter is not None:
            used, limit = self.counter
            top.append(Text(f"{used}/{limit}", style="$error" if used > limit else "$muted"))
        parts = [row(*top), Box(self.widget, border=True, border_style=color, padding=(0, 1))]
        if self.error:
            parts.append(Text(f"✗ {self.error}", style="$error"))
        elif self.hint:
            parts.append(Text(self.hint, style="$muted"))
        return col(*parts)
