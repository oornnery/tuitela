"""`ModalEditor`: draws a `ModalEditorState` (line numbers, the text, search matches and a status line).

    ModalEditor(m.editor, on_command=run, language="python", relative=True)    # run(m, EditorCommand)
    ModalEditor(m.editor, wrap=m.wrap)                                          # soft-wrap long lines
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from itertools import groupby
from typing import Any

from ...core.state import Field, Lines, clamp, line_bounds
from ...render.buffer import Buffer
from ...render.node import UNSET, Node, Rect, Row, Text, Widget
from ...render.style import Style, StyleLike
from ...render.text import char_width, str_width
from ..common import SELECTED_TEXT
from ..data.finder import fuzzy_filter
from ..input.autocomplete import Commands
from ..input.field import Input, TextArea, scroll_start
from ..input.wrap import WrapRow, screen_rows, wrap_top
from .modal import HERE, ModalEditorState
from .motions import COMMAND, INSERT, NORMAL, VISUAL, VISUAL_BLOCK, VISUAL_LINE

MODE_COLORS = {NORMAL: "$primary", INSERT: "$success", VISUAL: "$warning", VISUAL_LINE: "$warning",
               VISUAL_BLOCK: "$warning", COMMAND: "$secondary"}
MATCH = Style(fg="$bg", bg="$warning")


COMMAND_ROWS = 5  # rows of command names shown over the `:` prompt


class ModalEditor(Widget):
    """Draws a `ModalEditorState`: line numbers, the text (a `TextArea`), search matches and a status line with the
    mode, pending keys, `line:col` and the command prompt or the last message.

        ModalEditor(m.editor, on_command=run, language="python", relative=True)    # run(m, EditorCommand)

    Keys, pastes, clicks and the wheel go to it while it has the focus (tab indents in insert mode); the ex
    commands the state does not handle itself (`:w`, `:q`, `:e path`...) call `on_command`. Each text row is a
    click target `(id, line, x, first column, last column)`; the state turns a click into a cursor move.
    In a real terminal the cursor is the terminal's own, blinking: a bar in insert mode, a block in the
    others; drawn (headless, tests) it is an inverted cell in every mode and the colored mode tells them apart.

    `wrap=True` soft-wraps long lines at the last space that fits (as `TextArea(wrap=True)`), with no number on
    a line's next rows and no sideways scrolling; motions stay by line (j/k move a whole line, as Vim's default).
    Once drawn, `shown` is the range of lines on screen: (first, last + 1).

    `commands` are the ex commands of the app as (name, description) pairs: while `:` is being typed, the names
    that match it (fuzzy: `wq` finds `write-quit`) show in columns over the status line, the best match first
    with its description in a box, and tab completes it. `info` is the app's own text for the status line (the
    language, the size of the file...), shown at the right, before the position, except while a command is typed.
    """

    __slots__ = ("commands", "info", "language", "line_numbers", "relative", "shown", "size", "status", "wrap")
    own_targets = True
    default_focus = True

    def __init__(self, state: ModalEditorState, *, on_command: Callable | None = None, value: Any = UNSET,
                 key: Hashable | None = None, language: str | None = None, line_numbers: bool = True,
                 relative: bool = False, status: bool = True, wrap: bool = False,
                 commands: Sequence[tuple[str, str]] = (), info: str = "",
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, state=state, key=key, value=value, on={"command": on_command},
                         **layout)
        self.commands, self.info = commands, info
        self.language, self.line_numbers = language, line_numbers
        self.relative, self.status, self.wrap = relative, status, wrap
        self.shown: tuple[int, int] = (0, 0)
        self.size: tuple[int, int] | None = None  # text columns and rows of the last frame

    def _matching(self) -> list[tuple[str, str]]:
        """The commands that match what is typed after `:`, the best match first (all of them, in their own
        order, while nothing is typed). The match is fuzzy: the letters only need to appear in order."""
        s = self.state
        typed = s.prompt.value
        if s.mode != COMMAND or s.prompt_kind != ":" or " " in typed:
            return []
        return fuzzy_filter(typed, self.commands)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        found = self._matching()
        if found and getattr(msg, "name", None) == "tab":
            return self.state.set(prompt=Field(found[0][0])), ()
        new = self.state.handle(msg)
        if self.wrap and self.size is not None:  # the state scrolls by line: keep its top where the frame put it
            line, col = new.position
            top = wrap_top(new.lines, new.top, line, col, *self.size)
            new = new if top == new.top else new.set(top=top)
        return new, ((("command", new.request),) if new.request is not None else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        # shortcut: wrapped rows are not counted (costly on big files); fine for an editor that grows to fill
        return max_w, self.state.lines.count + (1 if self.status else 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        bar = 1 if self.status and rect.h > 1 else 0
        self._body(buf, Rect(rect.x, rect.y, rect.w, rect.h - bar))
        if bar:
            self._status_line().render(buf, Rect(rect.x, rect.y + rect.h - 1, rect.w, 1))
        found = self._matching()
        if found:  # over the status line: nothing typed marks nothing, so no help box yet
            marked = 0 if self.state.prompt.value else None
            menu = Commands(found, marked, None, rect.y + rect.h - 1, COMMAND_ROWS)
            height = min(menu.measure(rect.w)[1], rect.h - 1)
            buf.float(menu, Rect(rect.x, rect.y + rect.h - 1 - height, rect.w, height))

    def _marks(self, buf: Buffer, area: Rect, x: int, rows: list[WrapRow]) -> None:
        """What is painted over the text: the matches of the search and the block of a visual block."""
        s = self.state
        if s.highlight and s.search:
            self._matches(buf, area, x, rows)
        if s.mode == VISUAL_BLOCK:
            self._block(buf, area, x, rows)

    def _body(self, buf: Buffer, rect: Rect) -> None:
        s = self.state
        lines = s.lines
        here, col = s.position
        gutter = len(str(lines.count)) + 1 if self.line_numbers else 0
        area = Rect(rect.x + gutter, rect.y, max(0, rect.w - gutter), rect.h)
        self.size = (max(1, area.w), area.h)
        top = (wrap_top(lines, s.top, here, col, *self.size) if self.wrap
               else max(0, clamp(s.top, here - rect.h + 1, here)))
        if self.wrap:
            x, rows = area.x, screen_rows(lines, top, here, col, *self.size)
        else:
            x = area.x - self._skipped(area.w)
            rows = [WrapRow(n, a, b, 0, b - a) for n, (a, b) in enumerate(lines.spans(top, top + rect.h), top)]
        text = self._text(lines, rows)
        text.pin(self.focused and s.mode != COMMAND)
        text.render(buf, area)
        if text.focused and s.mode != INSERT and buf.cursor is not None:
            buf.cursor = (buf.cursor[0], buf.cursor[1], "block")  # a bar in insert mode, a block otherwise
        self.shown = (rows[0].line, rows[-1].line + 1)
        if gutter:
            self._numbers(buf, rect, rows, gutter)
        if area.w <= 0:
            return
        self._marks(buf, area, x, rows)
        for y, row in enumerate(rows, rect.y):
            last = row.b if row.b == row.end - row.start else row.b - 1  # a click past a wrapped row stays on that row
            buf.regions.append(((HERE, row.line, x, row.a, last), Rect(rect.x, y, rect.w, 1)))

    def _text(self, lines: Lines, rows: list[WrapRow]) -> TextArea:
        """The text area that draws `rows`, with the cursor and the visual span."""
        s = self.state
        text = TextArea("", language=self.language, wrap=self.wrap, style=self.style)
        if self.wrap:  # it reads only the rows on screen, so a huge line is not copied
            text.text, text.rows, offset = s.content, rows, 0
        else:
            offset = rows[0].start
            text.text = s.content[offset : rows[-1].end]
        text.cursor = s.cursor - offset
        a, b = s.visual_span() or (0, 0)
        a, b = max(0, a - offset), min(len(text.text), b - offset)
        text.selection = (a, b) if a < b else None
        return text

    def _skipped(self, width: int) -> int:
        """Columns scrolled out at the left while not wrapping."""
        start, end = line_bounds(self.state.content, self.state.cursor)
        line = self.state.content[start:end]
        return str_width(line[: scroll_start(line, self.state.cursor - start, width)])

    def _numbers(self, buf: Buffer, rect: Rect, rows: list[WrapRow], gutter: int) -> None:
        here = self.state.position[0]
        muted = (self.style | Style(fg="$muted")).cell
        bright = (self.style | Style(fg="$fg", bold=True)).cell
        for y, row in enumerate(rows, rect.y):
            if row.a:
                continue  # a wrapped line's next rows have no number
            i = row.line
            label = str(abs(i - here)) if self.relative and i != here else str(i + 1)
            buf.put(rect.x, y, label.rjust(gutter - 1), bright if i == here else muted, rect)

    def _matches(self, buf: Buffer, area: Rect, x: int, rows: list[WrapRow]) -> None:
        s, cell, size = self.state, (self.style | MATCH).cell, len(self.state.search)
        for (first, end), group in groupby(enumerate(rows, area.y), key=lambda item: item[1][1:3]):
            line = s.content[first:end]
            for y, row in group:
                start = line.find(s.search)
                while 0 <= start < row.b:
                    lo, hi = max(start, row.a), min(start + size, row.b)
                    if lo < hi and not start <= s.cursor - first < start + size:  # the cursor cell keeps its look
                        buf.put(x + str_width(line[row.a : lo]), y, line[lo:hi], cell, area)
                    start = line.find(s.search, start + size)

    def _block(self, buf: Buffer, area: Rect, left_x: int, rows: list[WrapRow]) -> None:
        """Paint the visual block (TextArea only draws spans); the cursor cell keeps its own look."""
        s, cell = self.state, (self.style | SELECTED_TEXT).cell
        first, last, left, end = s.block() or (0, -1, 0, None)
        for y, row in enumerate(rows, area.y):
            if not first <= row.line <= last:
                continue
            shown = s.content[row.start + row.a : row.start + row.b]
            x = left_x
            for j, ch in enumerate(shown, row.a):
                if left <= j and (end is None or j < end) and row.start + j != s.cursor:
                    buf.put(x, y, ch, cell, area)
                x += char_width(ch)

    def _status_line(self) -> Node:
        s = self.state
        badge = Text(f" {s.mode.upper()} ", style=Style(fg="$bg", bg=MODE_COLORS.get(s.mode, "$primary"), bold=True))
        if s.mode == COMMAND:
            middle: Node = Input(s.prompt, prefix=s.prompt_kind, grow=1).pin(self.focused)
        else:
            middle = Text(f" {s.message}".replace("\n", "  "), wrap=False, grow=1)  # :reg has one line per register
        line, col = s.position
        pending = "".join(k if len(k) == 1 else f"<{k}>" for k in s.pending)
        recording = f"recording @{s.macro_into}  " if s.macro_into else ""
        info = f"{self.info}  " if self.info and s.mode != COMMAND else ""
        right = Text(f" {recording}{pending}  {info}{'[+] ' if s.dirty else ''}{line + 1}:{col + 1} ",
                     style="$muted", wrap=False)
        return Row(badge, middle, right, style=self.style)
