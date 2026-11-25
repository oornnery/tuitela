"""`ModalEditor`: draws a `ModalEditorState` (line numbers, the text, search matches and a status line).

    ModalEditor(m.editor, on_command=run, language="python", relative=True)    # run(m, EditorCommand)
    ModalEditor(m.editor, wrap=m.wrap)                                          # soft-wrap long lines
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from itertools import accumulate
from typing import Any

from ...core.state import Field, Lines, clamp
from ...render.buffer import Buffer
from ...render.geometry import first_shown
from ...render.node import UNSET, Node, Rect, Row, Text, Widget
from ...render.style import Style, StyleLike
from ...render.text import char_width, str_width
from ..common import SELECTED_TEXT
from ..data.finder import fuzzy_match
from ..input.autocomplete import Commands
from ..input.field import Input, TextArea, scroll_start, wrap_rows, wrap_starts
from .modal import HERE, ModalEditorState
from .motions import COMMAND, INSERT, NORMAL, VISUAL, VISUAL_BLOCK, VISUAL_LINE

MODE_COLORS = {NORMAL: "$primary", INSERT: "$success", VISUAL: "$warning", VISUAL_LINE: "$warning",
               VISUAL_BLOCK: "$warning", COMMAND: "$secondary"}
MATCH = Style(fg="$bg", bg="$warning")
ScreenRow = tuple[int, int, int, int]  # (line in the shown part, first column, end column, x of the line's column 0)


COMMAND_ROWS = 5  # rows of command names shown over the `:` prompt

def _best_first(scored: tuple[int, int, tuple[str, str]]) -> tuple[int, int]:
    """Sort key of a (score, position, command): the higher score first, then the order they were given in."""
    return -scored[0], scored[1]

class ModalEditor(Widget):
    """Draws a `ModalEditorState`: line numbers, the text (a `TextArea`), search matches and a status line with the
    mode, pending keys, `line:col` and the command prompt or the last message.

        ModalEditor(m.editor, on_command=run, language="python", relative=True)    # run(m, EditorCommand)

    Keys, pastes, clicks and the wheel go to it while it has the focus (tab indents in insert mode); the ex
    commands the state does not handle itself (`:w`, `:q`, `:e path`...) call `on_command`. Each text row is a
    click target `(id, line, x of column 0)`; the state turns a click into a cursor move. In a real terminal the
    cursor is the terminal's own, blinking: a bar in insert mode, a block in the others; drawn (headless, tests) it
    is an inverted cell in every mode and the colored mode tells them apart.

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
        scored = [(found[0], i, c) for i, c in enumerate(self.commands)
                  if (found := fuzzy_match(typed, c[0])) is not None]
        return [c for _, _, c in sorted(scored, key=_best_first)]

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        found = self._matching()
        if found and getattr(msg, "name", None) == "tab":
            return self.state.set(prompt=Field(found[0][0])), ()
        new = self.state.handle(msg)
        if self.wrap and self.size is not None:  # the state scrolls by line: keep its top where the frame put it
            line, col = new.position
            top = _wrap_top_near(new.lines, new.top, line, col, *self.size)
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

    def _marks(self, buf: Buffer, area: Rect, shown: list[str], top: int, offset: int, rows: list) -> None:
        """What is painted over the text: the matches of the search and the block of a visual block."""
        s = self.state
        if s.highlight and s.search:
            self._matches(buf, area, shown, offset, rows)
        if s.mode == VISUAL_BLOCK:
            self._block(buf, area, shown, top, rows)

    def _body(self, buf: Buffer, rect: Rect) -> None:
        s = self.state
        lines = s.lines
        here, col = s.position
        gutter = len(str(lines.count)) + 1 if self.line_numbers else 0
        area = Rect(rect.x + gutter, rect.y, max(0, rect.w - gutter), rect.h)
        self.size = (max(1, area.w), area.h)
        top = (_wrap_top_near(lines, s.top, here, col, *self.size) if self.wrap
               else max(0, clamp(s.top, here - rect.h + 1, here)))
        shown = lines.window(top, top + rect.h)
        offset = lines.start(top)
        chunk = "\n".join(shown)
        span = s.visual_span()
        sel = (max(0, span[0] - offset), min(len(chunk), span[1] - offset)) if span else None
        text = TextArea(chunk, language=self.language, wrap=self.wrap, style=self.style)
        text.pin(self.focused and s.mode != COMMAND)
        text.cursor, text.selection = s.cursor - offset, sel if sel and sel[0] < sel[1] else None  # the visual span
        text.render(buf, area)
        if text.focused and s.mode != INSERT and buf.cursor is not None:
            buf.cursor = (buf.cursor[0], buf.cursor[1], "block")  # a bar in insert mode, a block otherwise
        rows = self._rows(shown, here - top, col, area)
        self.shown = (top + rows[0][0], top + rows[-1][0] + 1)
        if gutter:
            self._numbers(buf, rect, top, rows, gutter)
        if area.w <= 0:
            return
        self._marks(buf, area, shown, top, offset, rows)
        for y, (i, a, b, x0) in enumerate(rows, rect.y):
            last = b if b == len(shown[i]) else b - 1  # a click past a wrapped row stays on that row
            buf.regions.append(((HERE, top + i, x0, a, last), Rect(rect.x, y, rect.w, 1)))

    def _rows(self, shown: list[str], line: int, col: int, area: Rect) -> list[ScreenRow]:
        """The rows on screen: (index in `shown`, first column, end column, x of the line's column 0)."""
        if not self.wrap:
            cur = shown[line]
            x0 = area.x - str_width(cur[: scroll_start(cur, col, area.w)])
            return [(i, 0, len(text), x0) for i, text in enumerate(shown)]
        rows = wrap_rows(shown, max(1, area.w))
        here = max(r for r, (i, a, _) in enumerate(rows) if i == line and a <= col)
        first = first_shown(here, area.h)  # as the TextArea scrolls a line taller than the view
        return [(i, a, b, area.x - str_width(shown[i][:a])) for i, a, b in rows[first : first + area.h]]

    def _numbers(self, buf: Buffer, rect: Rect, top: int, rows: list[ScreenRow], gutter: int) -> None:
        here = self.state.position[0]
        muted = (self.style | Style(fg="$muted")).cell
        bright = (self.style | Style(fg="$fg", bold=True)).cell
        for y, (r, a, _, _) in enumerate(rows, rect.y):
            if a:
                continue  # a wrapped line's next rows have no number
            i = top + r
            label = str(abs(i - here)) if self.relative and i != here else str(i + 1)
            buf.put(rect.x, y, label.rjust(gutter - 1), bright if i == here else muted, rect)

    def _matches(self, buf: Buffer, area: Rect, shown: list[str], offset: int, rows: list[ScreenRow]) -> None:
        s, cell, size = self.state, (self.style | MATCH).cell, len(self.state.search)
        offsets = list(accumulate((len(line) + 1 for line in shown), initial=offset))
        for y, (i, a, b, x0) in enumerate(rows, area.y):
            line = shown[i]
            start = line.find(s.search)
            while 0 <= start < b:
                at, lo, hi = offsets[i] + start, max(start, a), min(start + size, b)
                if lo < hi and not at <= s.cursor < at + size:  # the cursor cell keeps its inverted look
                    buf.put(x0 + str_width(line[:lo]), y, line[lo:hi], cell, area)
                start = line.find(s.search, start + size)

    def _block(self, buf: Buffer, area: Rect, shown: list[str], top: int, rows: list[ScreenRow]) -> None:
        """Paint the visual block (TextArea only draws spans); the cursor cell keeps its own look."""
        s, cell = self.state, (self.style | SELECTED_TEXT).cell
        first, last, left, end = s.block() or (0, -1, 0, None)
        here = s.position
        for y, (i, a, b, x0) in enumerate(rows, area.y):
            if not first <= top + i <= last:
                continue
            line = shown[i]
            lo = max(left, a)
            x = x0 + str_width(line[:lo])
            for j in range(lo, b if end is None else min(end, b)):
                if (top + i, j) != here:
                    buf.put(x, y, line[j], cell, area)
                x += char_width(line[j])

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


def wrap_top(lines: list[str], top: int, line: int, col: int, width: int, height: int) -> int:
    """The first line shown while wrapping at `width`: `top` moved as little as possible so the cursor's row fits
    in `height` rows, starting with a whole line as Vim does (a line taller than the view scrolls inside it)."""
    top = max(0, clamp(top, line - height + 1, line))
    counts = [len(wrap_starts(text, width)) for text in lines[top:line]]
    used = sum(counts) + sum(1 for a in wrap_starts(lines[line], width)[1:] if a <= col) + 1
    for n in counts:
        if used <= height:
            break
        used, top = used - n, top + 1
    return top


def _wrap_top_near(lines: Lines, top: int, line: int, col: int, width: int, height: int) -> int:
    """`wrap_top` reading only the lines that can be on screen with the cursor's line (not the whole text)."""
    first = max(0, line - height + 1)
    return first + wrap_top(lines.window(first, line + 1), top - first, line - first, col, width, height)
