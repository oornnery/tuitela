"""The editor's screen: header, buffer tabs, the optional file tree, the text with its overview bar, the search
results, an info line and the footer."""

from __future__ import annotations

from tuitela import ClosableTabs, Footer, List, Node, Panel, Text, Tree, col, row, spacer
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
    """A one-column map of the whole file: the visible part as a thumb and the search matches as dots.
    A click on a row jumps to that part of the file. Drawn beside a `ModalEditor` of the same height."""

    __slots__ = ("editor", "marks", "total")

    def __init__(self, editor: ModalEditor, total: int, marks: frozenset[int] = frozenset(), **layout) -> None:
        super().__init__(None, **layout)
        self.editor, self.total, self.marks = editor, max(1, total), marks

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 1, 1

    def _render(self, buf: Screen, rect: Rect) -> None:
        top, end = self.editor.shown  # the lines the editor (drawn just before, on the left) shows
        scale = self.total / max(1, rect.h)  # lines per row
        thumb = (self.style | Style(fg="$primary")).cell
        track = (self.style | Style(fg="$border")).cell
        mark = (self.style | Style(fg="$warning", bold=True)).cell
        for r in range(rect.h):
            first, last = int(r * scale), max(int(r * scale) + 1, int((r + 1) * scale))
            visible = first < end and last > top
            hit = any(first <= i < last for i in self.marks)
            char = MARK if hit else THUMB if visible else TRACK
            cell = thumb if visible else mark if hit else track
            buf.put(rect.x, rect.y + r, char, cell, rect)
            buf.regions.append((("overview", first + 1), Rect(rect.x, rect.y + r, 1, 1)))


class BufferTabs(ClosableTabs):
    """The buffer tabs take clicks (switch, ×) but never the focus: the keys stay with the editor."""

    __slots__ = ()
    focusable = False


def label(buf: Buffer) -> str:
    return buf.name + (" +" if buf.editor.dirty else "")


def matches(buf: Buffer) -> frozenset[int]:
    """Line numbers (0-based) with matches of the editor's search while it is highlighted."""
    s = buf.editor
    if not (s.highlight and s.search):
        return frozenset()
    return frozenset(i for i, line in enumerate(s.text.split("\n")) if s.search in line)


def header(m: Editor) -> Node:
    buf = m.current
    name = m.shown(buf.path) if buf.path else "[new file]"
    unsaved = len(m.dirty)
    return row(Text(" tuitela edit ", style="bold $bg on $primary"), Text(f" {name}", style="bold", wrap=False),
               Text(" [modified]" if buf.editor.dirty else "", style="$warning", wrap=False), spacer(),
               Text(f"{unsaved} unsaved  " if unsaved else "", style="$warning", wrap=False),
               Text(f"{m.root.name} ", style="$muted", wrap=False))


def info(m: Editor) -> Node:
    s = m.current.editor
    line, column = s.position
    total = s.text.count("\n") + 1
    language = language_of(m.current.path) or "plain text"
    parts = (language, f"{total} lines", f"Ln {line + 1}, Col {column + 1}", f"{100 * (line + 1) // total}%",
             "relative" if m.relative else "absolute", "wrap" if m.wrap else "nowrap", "utf-8")
    return Text(" " + " · ".join(parts), style="$muted", wrap=False)


def hit_row(hit: Hit) -> Text:
    return Text((f"{hit.file}", "$secondary"), (f":{hit.line}  ", "$muted"), hit.text, wrap=False)


def body(m: Editor) -> Node:
    buf = m.current
    s = buf.editor
    total = s.text.count("\n") + 1
    editor = ModalEditor(s, on_command=run, language=language_of(buf.path), relative=m.relative,
                         wrap=m.wrap, grow=1)
    text = row(editor, Overview(editor, total, matches(buf)), grow=1)
    if m.tree is None:
        return text
    tree = Panel(Tree(m.tree, on_select=picked), title=m.root.name, width=TREE_WIDTH, padding=0)
    return row(tree, text, grow=1)


def view(m: Editor):
    parts = [header(m), BufferTabs([label(b) for b in m.buffers], m.active, on_change=switch_to,
                                   on_close=close_buffer), body(m)]
    if m.results:
        title = f"{len(m.hits)} matches for {m.query!r} · enter opens · f4 hides"
        parts.append(Panel(List(m.hits, render=hit_row, on_select=jump), title=title, height=RESULTS_ROWS,
                           padding=0))
    return col(*parts, info(m), Footer())
