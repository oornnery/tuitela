"""What the bench does. Its two parts are other examples, with models of their own: `in_files` and `in_editor` run
one of their functions on the part of the project of the conversation on the screen."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from editor import commands as editing
from editor.files import Stamp, scan
from editor.model import Editor
from explorer.state import Explorer, key_of
from explorer.update import reload

from tuitela import TreeNode, Update, fx, set_at
from tuitela.widgets.editor.modal import EditorCommand

from ..mentions import project_files
from ..state import Chat
from .state import new_bench

EX_COMMANDS = ("w", "wa", "wq", "e", "edit", "bn", "bp", "bd", "find", "set")  # of the editor's, those that fit here


@dataclass(frozen=True)
class Act:
    """Call `fn` with the part of the bench this is sent to."""

    fn: Callable


@dataclass(frozen=True)
class OpenFile:
    """The tree picked a file (its path in the project)."""

    name: str


@dataclass(frozen=True)
class Closed:
    """A file was closed: the keys go to what shows now."""


part, in_files, in_editor = Update(), Update(), Update()


@part.on(Act)
def act(m: Explorer | Editor, msg: Act):
    return msg.fn(m)


def files_path(m: Chat) -> tuple:
    return ("benches", m.bench_at, "files")


def editor_path(m: Chat) -> tuple:
    return ("benches", m.bench_at, "editor")


in_files.mount(files_path, part, when="bench")
in_editor.mount(editor_path, part, when="bench")


def change(m: Chat, **fields) -> Chat:
    """The bench of this project with `fields` changed."""
    return m.set(benches=set_at(m.benches, m.bench_at, m.bench.set(**fields)))


def on_part(side: Update, m: Chat, fn: Callable) -> tuple[Chat, list]:
    """`fn` on one part of the bench (`in_files`, `in_editor`): the chat and the commands."""
    result = side(m, Act(fn))
    return result if isinstance(result, tuple) else (result, [])


# ---------------------------------------------------------------- showing and hiding


def ready(m: Chat) -> tuple[Chat, list]:
    """The bench of this project on the screen, made the first time."""
    if m.bench is not None:
        return m.set(bench_open=True), []
    return on_part(in_editor, m.set(benches=(*m.benches, new_bench(m.root)), bench_open=True), index)


def index(m: Editor):
    """List the project's files for `:find`."""
    return m, fx.work(partial(scan, m.root), name=("index", str(m.root)), on_done=editing.scanned)


def cmd_files(m: Chat, _arg: str = ""):
    """/files (f6): show or hide the files of the project."""
    if m.bench_shown:
        return m.set(bench_open=False), fx.focus("draft")
    m, first = ready(m)
    m, shown = show(m)
    return m, [first, shown]


def show(m: Chat) -> tuple[Chat, list]:
    """The keys go to what the bench shows: the open file, or the tree, listed again."""
    if m.bench.on_editor:
        return on_part(in_editor, m, partial(editing.switch_to, index=m.bench.editor.active))
    m, looked = on_part(in_files, m, reload)
    return m, [looked, fx.focus((*files_path(m), "tree"))]


def pick_tab(m: Chat, i: int):
    """The first tab is the tree; the others are the open files."""
    m = change(m, editing=i > 0)
    return on_part(in_editor, m, partial(editing.switch_to, index=i - 1)) if i else show(m)


def close_tab(m: Chat, i: int):
    """× on a file closes it (it asks when there are unsaved changes); on the tree, it hides the bench."""
    return on_part(in_editor, m, partial(editing.close_buffer, index=i - 1, then=drop)) if i else cmd_files(m)


def drop(m: Editor, index: int):
    return editing.drop(m, index)[0], fx.send(Closed())


def after_close(m: Chat):
    return show(change(m, editing=m.bench.on_editor)) if m.bench_shown else m


# ---------------------------------------------------------------- opening


def cmd_edit(m: Chat, name: str = ""):
    """/edit file: open a file of the project in the editor."""
    m, first = ready(m)
    m, reading = on_part(in_editor, change(m, editing=True), partial(editing.open_file, name=name))
    return m, [first, reading]


def edit_options(m: Chat) -> list[tuple[str, str]]:
    return [(name, "") for name in project_files(m.root)]


def edit_marked(m: Chat):
    return cmd_edit(m, m.bench.files.key)


def picked(m: Explorer, node: TreeNode):
    """Enter or a click on the marked file; the chat opens it, since the tree knows only itself."""
    return m, fx.send(OpenFile(key_of(m.root, node.data))) if m.on_file else None


def open_picked(m: Chat, msg: OpenFile):
    return cmd_edit(m, msg.name)


# ---------------------------------------------------------------- the editor inside the chat


def run(m: Editor, cmd: EditorCommand):
    """The ex commands. Here `:q` closes the file, not the app."""
    if cmd.name in ("q", "bd"):
        return drop(m, m.active) if cmd.bang else editing.close_buffer(m, m.active, then=drop)
    if cmd.name not in EX_COMMANDS:
        return m, fx.toast(f"no :{cmd.name} here (:q closes the file, f6 hides the files)", "warning")
    if cmd.name == "wq":
        return editing.save(m, cmd.args, then=written_and_closed)
    return editing.run(m, cmd)


def written_and_closed(m: Editor, result: tuple[Path, str, Stamp]):
    m, said = editing.written(m, result)
    i = m.index_of(result[0])
    if i is None or m.buffers[i].editor.dirty:  # typed in while it was written
        return m, said
    m, focus = drop(m, i)
    return m, [said, focus]


# ---------------------------------------------------------------- the agent writes too


def stale(m: Editor) -> list[int]:
    """The open files that changed on disk and have nothing of yours to lose."""
    return [i for i, b in enumerate(m.buffers) if not b.editor.dirty and editing.changed_outside(b)]


def follow_disk(m: Chat):
    """A command, or another program, changes files without saying so."""
    return on_part(in_editor, m, read_again) if stale(m.bench.editor) else m


def read_again(m: Editor):
    return m, [editing.reload(m, i)[1] for i in stale(m)]


def agent_wrote(m: Chat, name: str) -> tuple[Chat, list]:
    """The agent changed a file: the tree and the open copy follow it."""
    m, looked = on_part(in_files, m, reload)
    m, read = on_part(in_editor, m, partial(follow, name=name))
    return m, [looked, read]


def follow(m: Editor, name: str):
    m, indexed = index(m)
    i = m.index_of((m.root / name).resolve())
    if i is None:
        return m, indexed
    if m.buffers[i].editor.dirty:
        return m, [indexed, fx.toast(f"the assistant changed {name} too: :e! reads its version, :w asks before "
                                     "saving yours over it", "warning", "Unsaved changes")]
    m, read = editing.reload(m, i)
    return m, [indexed, read]


def unsaved(m: Chat) -> list[str]:
    """The files with changes that quitting would lose, in every project."""
    return [b.name for bench in m.benches for b in bench.editor.dirty]
