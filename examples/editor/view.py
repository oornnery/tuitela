"""The editor's screen: header, buffer tabs, the optional file tree, the text with its overview bar, the search
results, an info line and the footer."""

from __future__ import annotations

from tuitela import Align, Help, Layers, List, Panel, Row, Spacer, Tabs, Text, Tree
from tuitela.core.state import Lines
from tuitela.render.style import Style
from tuitela.widget import Buffer as Screen
from tuitela.widget import Node, Rect
from tuitela.widgets.editor.view import ModalEditor

from .commands import COMMANDS, close_buffer, counted, jump, picked, run, switch_to
from .files import language_of
from .model import LEADER, MENU, RESULTS_ROWS, Buffer, Editor, Hit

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


MENU_MARGIN = (2, 1)  # rows and columns between the key menu and the corner: it stays over the text


def label(buf: Buffer) -> str:
    return buf.name + (" +" if buf.editor.dirty else "")


def found(lines: Lines, first: int, last: int, search: str) -> bool:
    """`search` is in one of the lines `first` to `last - 1` (one scan of their text, no split)."""
    end = lines.start(last) - 1 if last < lines.count else len(lines.text)
    return lines.text.find(search, lines.start(first), end) >= 0


def header(m: Editor):
    buf = m.current
    unsaved = len(m.dirty)
    with Row():
        yield Text(" tuitela edit ", style="bold $bg on $primary")
        yield Text(f" {m.shown(buf.path) if buf.path else '[new file]'}", style="bold", wrap=False)
        if buf.editor.dirty:
            yield Text(" [modified]", style="$warning", wrap=False)
        yield Spacer()
        if unsaved:
            yield Text(f"{unsaved} unsaved  ", style="$warning", wrap=False)
        yield Text(("f1", "$primary"), (" keys ", "$muted"), wrap=False)


def info(m: Editor) -> str:
    """The app's part of the editor's status line: it sits between the mode and the position, which the editor
    shows itself. The options appear only while they are on."""
    s = m.current.editor
    total = s.lines.count
    parts = [language_of(m.current.path) or "plain text", counted(total, "line"),
             f"{100 * (s.position[0] + 1) // total}%"]
    parts += ["relative"] * m.relative + ["wrap"] * m.wrap
    return " · ".join(parts)


def hit_row(hit: Hit) -> Text:
    return Text((f"{hit.file}", "$secondary"), (f":{hit.line}  ", "$muted"), hit.text, wrap=False)


def body(m: Editor):
    buf = m.current
    editor = ModalEditor(buf.editor, on_command=run, language=language_of(buf.path), relative=m.relative,
                         wrap=m.wrap, commands=COMMANDS, info=info(m), grow=1)
    with Row(grow=1):
        if m.tree is not None:
            with Panel(title=m.root.name, width=TREE_WIDTH, padding=0):
                yield Tree(m.tree, on_pick=picked)
        yield editor
        yield Overview(editor)


def view(m: Editor):
    with Layers(grow=1):
        yield screen(m)
        if m.current.editor.pending == (LEADER,):  # space was pressed: what the next key does, over the corner
            keys = [(key, what) for key, what, _ in MENU]
            yield Align(Panel(Help(keys, rows=True), title="Space", style="on $surface"), "right", "bottom",
                        margin=MENU_MARGIN)


def screen(m: Editor):
    yield from header(m)
    # the buffer tabs take clicks (switch, ×) but never the focus: the keys stay with the editor
    yield Tabs([label(b) for b in m.buffers], m.active, on_change=switch_to, on_close=close_buffer, focusable=False)
    yield from body(m)
    if m.results:
        title = f"{counted(len(m.hits), 'match', 'matches')} for {m.query!r} · enter opens · f4 hides"
        with Panel(title=title, height=RESULTS_ROWS, padding=0):
            yield List(m.hits, render=hit_row, on_pick=jump)

