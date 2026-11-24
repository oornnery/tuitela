"""The editor's screen: header, buffer tabs, the optional file tree, the text with its overview bar, the search
results, an info line and the footer."""

from __future__ import annotations

from tuitela import Col, Footer, List, Node, Panel, Row, Spacer, Tabs, Text, Tree
from tuitela.core.state import Lines
from tuitela.render.buffer import Buffer as Screen
from tuitela.render.node import Rect
from tuitela.render.style import Style
from tuitela.widgets.editor.view import ModalEditor

from .commands import close_buffer, jump, picked, run, switch_to
from .files import language_of
from .model import RESULTS_ROWS, Buffer, Editor, Hit

TREE_WIDTH = 28
THUMB, TRACK, MARK = "┃", "│", "•"


class Overview(Node):
    """A one-column map of the whole file: the visible part as a thumb and the search matches (while they are
    highlighted) as dots. A click on a row jumps to that part of the file. Drawn beside a `ModalEditor` of the same
    height."""

    __slots__ = ("editor",)

    def __init__(self, editor: ModalEditor, **layout) -> None:
        super().__init__(None, **layout)
        self.editor = editor

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 1, 1

    def _render(self, buf: Screen, rect: Rect) -> None:
        top, end = self.editor.shown  # the lines the editor (drawn just before, on the left) shows
        s = self.editor.state
        lines, search = s.lines, s.search if s.highlight else ""
        scale = lines.count / max(1, rect.h)  # lines per row
        thumb = (self.style | Style(fg="$primary")).cell
        track = (self.style | Style(fg="$border")).cell
        mark = (self.style | Style(fg="$warning", bold=True)).cell
        for r in range(rect.h):
            first, last = int(r * scale), max(int(r * scale) + 1, int((r + 1) * scale))
            visible = first < end and last > top
            hit = bool(search) and found(lines, first, last, search)
            char = MARK if hit else THUMB if visible else TRACK
            cell = thumb if visible else mark if hit else track
            buf.put(rect.x, rect.y + r, char, cell, rect)
            buf.regions.append((("overview", first + 1), Rect(rect.x, rect.y + r, 1, 1)))


def label(buf: Buffer) -> str:
    return buf.name + (" +" if buf.editor.dirty else "")


def found(lines: Lines, first: int, last: int, search: str) -> bool:
    """`search` is in one of the lines `first` to `last - 1` (one scan of their text, no split)."""
    end = lines.start(last) - 1 if last < lines.count else len(lines.text)
    return lines.text.find(search, lines.start(first), end) >= 0


def header(m: Editor) -> Node:
    buf = m.current
    name = m.shown(buf.path) if buf.path else "[new file]"
    unsaved = len(m.dirty)
    return Row(Text(" tuitela edit ", style="bold $bg on $primary"), Text(f" {name}", style="bold", wrap=False),
               Text(" [modified]" if buf.editor.dirty else "", style="$warning", wrap=False), Spacer(),
               Text(f"{unsaved} unsaved  " if unsaved else "", style="$warning", wrap=False),
               Text(f"{m.root.name} ", style="$muted", wrap=False))


def info(m: Editor) -> Node:
    s = m.current.editor
    line, column = s.position
    total = s.lines.count
    language = language_of(m.current.path) or "plain text"
    parts = (language, f"{total} lines", f"Ln {line + 1}, Col {column + 1}", f"{100 * (line + 1) // total}%",
             "relative" if m.relative else "absolute", "wrap" if m.wrap else "nowrap", "utf-8")
    return Text(" " + " · ".join(parts), style="$muted", wrap=False)


def hit_row(hit: Hit) -> Text:
    return Text((f"{hit.file}", "$secondary"), (f":{hit.line}  ", "$muted"), hit.text, wrap=False)


def body(m: Editor) -> Node:
    buf = m.current
    editor = ModalEditor(buf.editor, on_command=run, language=language_of(buf.path), relative=m.relative,
                         wrap=m.wrap, grow=1)
    text = Row(editor, Overview(editor), grow=1)
    if m.tree is None:
        return text
    tree = Panel(Tree(m.tree, on_select=picked), title=m.root.name, width=TREE_WIDTH, padding=0)
    return Row(tree, text, grow=1)


def view(m: Editor):
    # the buffer tabs take clicks (switch, ×) but never the focus: the keys stay with the editor
    tabs = Tabs([label(b) for b in m.buffers], m.active, on_change=switch_to, on_close=close_buffer, focusable=False)
    title = f"{len(m.hits)} matches for {m.query!r} · enter opens · f4 hides"
    results = Panel(List(m.hits, render=hit_row, on_select=jump), title=title, height=RESULTS_ROWS,
                    padding=0) if m.results else None
    return Col(header(m), tabs, body(m), results, info(m), Footer())
