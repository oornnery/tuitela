"""`ModalEditor`: draws a `ModalEditorState` (line numbers, the text, search matches and a status line).

    ModalEditor(m.editor, on_command=run, language="python", relative=True)    # run(m, EditorCommand)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...core.state import clamp
from ...layout.stack import row
from ...render.buffer import Buffer
from ...render.node import UNSET, Node, Rect, Text, Widget
from ...render.style import Style, StyleLike
from ...render.text import char_width, str_width
from ..common import SELECTED_TEXT
from ..input.field import Input, TextArea, scroll_start
from .modal import HERE, ModalEditorState
from .motions import COMMAND, INSERT, NORMAL, VISUAL, VISUAL_BLOCK, VISUAL_LINE, nth_line

MODE_COLORS = {NORMAL: "$primary", INSERT: "$success", VISUAL: "$warning", VISUAL_LINE: "$warning",
               VISUAL_BLOCK: "$warning", COMMAND: "$secondary"}
MATCH = Style(fg="$bg", bg="$warning")


class ModalEditor(Widget):
    """Draws a `ModalEditorState`: line numbers, the text (a `TextArea`), search matches and a status line with the
    mode, pending keys, `line:col` and the command prompt or the last message.

        ModalEditor(m.editor, on_command=run, language="python", relative=True)    # run(m, EditorCommand)

    Keys, pastes, clicks and the wheel go to it while it has the focus (tab indents in insert mode); the ex
    commands the state does not handle itself (`:w`, `:q`, `:e path`...) call `on_command`. Each text row is a
    click target `(id, line, x of column 0)`; the state turns a click into a cursor move. The cursor is a block
    in every mode (a terminal cell cannot draw a bar); the colored mode tells them apart.
    """

    __slots__ = ("language", "line_numbers", "relative", "status")
    own_targets = True
    default_focus = True

    def __init__(self, state: ModalEditorState, *, on_command: Callable | None = None, value: Any = UNSET,
                 key: Hashable | None = None, language: str | None = None, line_numbers: bool = True,
                 relative: bool = False, status: bool = True, focused: bool | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, state=state, focused=focused, key=key, value=value, on={"command": on_command},
                         **layout)
        self.language, self.line_numbers = language, line_numbers
        self.relative, self.status = relative, status

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        new = self.state.handle(msg)
        return new, ((("command", new.request),) if new.request is not None else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, self.state.text.count("\n") + 1 + (1 if self.status else 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        bar = 1 if self.status and rect.h > 1 else 0
        self._body(buf, Rect(rect.x, rect.y, rect.w, rect.h - bar))
        if bar:
            self._status_line().render(buf, Rect(rect.x, rect.y + rect.h - 1, rect.w, 1))

    def _body(self, buf: Buffer, rect: Rect) -> None:
        s = self.state
        lines = s.text.split("\n")
        here, col = s.position
        top = max(0, clamp(s.top, here - rect.h + 1, here))
        shown = lines[top : top + rect.h]
        gutter = len(str(len(lines))) + 1 if self.line_numbers else 0
        if gutter:
            self._numbers(buf, rect, top, len(shown), gutter)
        offset = nth_line(s.text, top)
        chunk = "\n".join(shown)
        span = s.visual_span()
        sel = (max(0, span[0] - offset), min(len(chunk), span[1] - offset)) if span else None
        area = Rect(rect.x + gutter, rect.y, max(0, rect.w - gutter), rect.h)
        text = TextArea(chunk, focused=self.focused and s.mode != COMMAND, language=self.language, style=self.style)
        text.cursor, text.selection = s.cursor - offset, sel if sel and sel[0] < sel[1] else None  # the visual span
        text.render(buf, area)
        if area.w <= 0:
            return
        line = lines[here]
        x0 = area.x - str_width(line[: scroll_start(line, col, area.w)])
        if s.highlight and s.search:
            self._matches(buf, area, shown, top, x0)
        if s.mode == VISUAL_BLOCK:
            self._block(buf, area, shown, top, x0)
        for r in range(len(shown)):
            buf.regions.append(((HERE, top + r, x0), Rect(rect.x, rect.y + r, rect.w, 1)))

    def _numbers(self, buf: Buffer, rect: Rect, top: int, count: int, gutter: int) -> None:
        here = self.state.position[0]
        muted = (self.style | Style(fg="$muted")).cell
        bright = (self.style | Style(fg="$fg", bold=True)).cell
        for r in range(count):
            i = top + r
            label = str(abs(i - here)) if self.relative and i != here else str(i + 1)
            buf.put(rect.x, rect.y + r, label.rjust(gutter - 1), bright if i == here else muted, rect)

    def _matches(self, buf: Buffer, area: Rect, shown: list[str], top: int, x0: int) -> None:
        s, cell = self.state, (self.style | MATCH).cell
        offset = nth_line(s.text, top)
        for r, line in enumerate(shown):
            start = line.find(s.search)
            while start >= 0:
                at = offset + start
                if not at <= s.cursor < at + len(s.search):  # the cursor cell keeps its inverted look
                    buf.put(x0 + str_width(line[:start]), area.y + r, s.search, cell, area)
                start = line.find(s.search, start + len(s.search))
            offset += len(line) + 1

    def _block(self, buf: Buffer, area: Rect, shown: list[str], top: int, x0: int) -> None:
        """Paint the visual block (TextArea only draws spans); the cursor cell keeps its own look."""
        s, cell = self.state, (self.style | SELECTED_TEXT).cell
        first, last, left, end = s.block() or (0, -1, 0, None)
        here = s.position
        for r, line in enumerate(shown):
            if not first <= top + r <= last:
                continue
            x = x0 + str_width(line[:left])
            for j in range(left, len(line) if end is None else min(end, len(line))):
                if (top + r, j) != here:
                    buf.put(x, area.y + r, line[j], cell, area)
                x += char_width(line[j])

    def _status_line(self) -> Node:
        s = self.state
        badge = Text(f" {s.mode.upper()} ", style=Style(fg="$bg", bg=MODE_COLORS.get(s.mode, "$primary"), bold=True))
        if s.mode == COMMAND:
            middle: Node = Input(s.prompt, prefix=s.prompt_kind, focused=self.focused, grow=1)
        else:
            middle = Text(f" {s.message}".replace("\n", "  "), wrap=False, grow=1)  # :reg has one line per register
        line, col = s.position
        pending = "".join(k if len(k) == 1 else f"<{k}>" for k in s.pending)
        recording = f"recording @{s.macro_into}  " if s.macro_into else ""
        right = Text(f" {recording}{pending}  {'[+] ' if s.dirty else ''}{line + 1}:{col + 1} ", style="$muted",
                     wrap=False)
        return row(badge, middle, right, style=self.style)
