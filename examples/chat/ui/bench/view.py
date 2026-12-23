"""The bench on the screen: a tab for the tree and one for each open file."""

from __future__ import annotations

from editor import commands as editing
from editor.files import language_of
from editor.model import Editor
from editor.view import info, label
from explorer.view import body

from tuitela import Help, Scope, Tabs
from tuitela.widgets.editor.view import ModalEditor

from ..state import Chat
from .update import EX_COMMANDS, close_tab, editor_path, files_path, pick_tab, picked, run

CLOSES = ("q", "Close the file. One with changes asks first.")
COMMANDS = (*(c for c in editing.COMMANDS if c[0] in EX_COMMANDS), CLOSES)
FILE_KEYS = (("enter", "edit"), ("/", "search"), ("n", "new"), ("r", "rename"), ("d", "delete"), ("f6", "hide"))


def bench_view(m: Chat):
    bench = m.bench
    active = bench.editor.active + 1 if bench.on_editor else 0
    yield Tabs(["files", *map(label, bench.open)], active, on_change=pick_tab, on_close=close_tab, focusable=False)
    if bench.on_editor:
        yield Scope(open_file(bench.editor), editor_path(m), grow=1)
    else:
        yield Scope(body(bench.files, on_pick=picked, bottom=Help(FILE_KEYS, wrap=False)), files_path(m), grow=1)


def open_file(m: Editor) -> ModalEditor:
    buf = m.current
    return ModalEditor(buf.editor, on_command=run, language=language_of(buf.path), relative=m.relative, wrap=m.wrap,
                       commands=COMMANDS, info=info(m), grow=1)
