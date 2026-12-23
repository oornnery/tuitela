"""What the editor does: open, save (one or all), close, quit, search the project, jump and undo.

Every function here is a callback `(model, ...) -> model | (model, cmd)`; the keys live in `keys.py`.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

from tuitela import Code, ListState, Quit, Text, TreeNode, TreeState, file_roots, fx
from tuitela.core.state import line_bounds
from tuitela.core.worker import Work
from tuitela.widgets.editor.modal import EditorCommand, ModalEditorState, feed

from .files import Stamp, grep, head, language_of, read, scan, stamp, write, write_all
from .model import Buffer, Editor, Hit, mapped

SAVE_AND_QUIT, QUIT_ANYWAY = "Save all and quit", "Quit without saving"
UNDO_LIMIT = 50  # undo steps the history dialog lists
# the ex commands, as the `:` prompt lists them: (name, what it does)
COMMANDS = (("w", "Write the buffer to disk. With a path, write it there: :w notes.txt"),
            ("wa", "Write every buffer that changed."), ("wq", "Write the buffer and quit."),
            ("q", "Quit. Buffers with changes ask first."),
            ("e", "Open a file: :e src/app.py. :e! reads this one again, without your changes."),
            ("bn", "Go to the next buffer."), ("bp", "Go to the previous buffer."), ("bd", "Close this buffer."),
            ("grep", "Search the project: :grep text"), ("find", "Find a file by name."),
            ("help", "Show every key."), ("set", "Set an option: wrap, nowrap, rnu, nornu"))
KEYS = (("i a I A o O", "insert"), ("esc", "back to normal"), ("h j k l w b e ge W B E 0 ^ $", "move"),
        ("gg G H M L { } % f t ; ,", "jump"), ("d c y g~ + motion", "operators (dd cc yy)"),
        ("iw aw i\" i( i{", "objects"), ("x r J gJ ~ p P >> <<", "edit"), ("u ctrl+r .", "undo, redo, repeat"),
        ("v V ctrl+v (I A)", "visual, line, block"), ("\"a y d p, \"A, \"0 \"1 \"_, :reg", "registers"),
        ("ma 'a `a '' ``, :marks", "marks"), ("qa q @a @@", "macros"), ("/ ? n N *", "search the file"),
        ("space f, ctrl+p", "find a file"), ("ctrl+f, :grep text", "search the project"),
        ("ctrl+g, :42", "go to line"), ("ctrl+b", "file tree"), ("gt gT :bn :bp, click a tab", "buffers"),
        (":bd, click ×", "close a buffer"), (":e :w :wa :q :q! :wq, ctrl+s", "files (ctrl+s saves all)"),
        (":s/a/b/g :%s :noh", "replace"), ("f2, :set rnu", "relative numbers"),
        ("f5, :set wrap / nowrap", "wrap long lines"), ("f3", "undo history"),
        ("f4", "show or hide the search results"), ("space", "menu of the app's own keys"),
        ("ctrl+t", "theme"))


# what `:e`, `:grep` and `:set` say when their argument is missing or wrong
USAGE = {"e": ":e needs a path: :e src/app.py", "edit": ":edit needs a path: :edit src/app.py",
         "grep": ":grep needs a text: :grep TODO", "set": ":set takes wrap, nowrap, rnu or nornu"}


def counted(n: int, one: str, many: str = "") -> str:
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def editor_focus(m: Editor):
    return fx.focus(m.focus_path)


# ---------------------------------------------------------------- opening


def start(root: Path, name: str | None = None) -> tuple[Editor, list]:
    """The first model and the startup jobs: index the project, focus the editor, open `name` if given."""
    model = Editor(root=root)
    init: list = [fx.work(partial(scan, root), name="scan", on_done=scanned), editor_focus(model)]
    if name:
        init.append(reading((root / name).resolve()))
    return model, init


def scanned(m: Editor, files: tuple[str, ...]) -> Editor:
    return m.set(files=files)


def open_file(m: Editor, name: str, line: int = 0):
    """Open `name` (relative to the project, or absolute), or switch to it when it is open; then go to `line`."""
    path = (m.root / name).resolve()
    if refused(m, path):
        return m, outside(m, path)
    known = m.index_of(path)
    if known is None:
        return m, reading(path, line)
    switched = m.set(active=known)
    return go_to(switched, line) if line else (switched, editor_focus(switched))


def refused(m: Editor, path: Path) -> bool:
    return m.confined and not path.is_relative_to(m.root.resolve())


def outside(m: Editor, path: Path):
    return fx.toast(f"{path} is outside {m.root.name}", "error", "Not in the project")


def reading(path: Path, line: int = 0) -> Work:
    return fx.work(partial(read, path), name=("read", str(path)), on_done=partial(opened, line=line),
                on_error=partial(failed, action="read"))


def opened(m: Editor, result: tuple[Path, str, Stamp], *, line: int):
    path, text, seen = result
    editor = mapped(ModalEditorState(rows=m.rows)).load(text)
    fresh = Buffer(editor.set(message=f'"{path.name}"' + ("" if text else " is new or empty")), path, seen)
    first = m.current
    if first.path is None and not first.editor.dirty and not first.editor.text:  # the empty start buffer
        m = m.with_current(fresh)
    else:
        m = m.set(buffers=(*m.buffers, fresh), active=len(m.buffers))
    return go_to(m, line) if line else (m, editor_focus(m))


def reload(m: Editor, index: int, *, force: bool = False):
    """Read the file of a buffer again; its unsaved changes are kept unless `force`."""
    path = m.buffers[index].path
    if path is None:
        return m, fx.toast("this buffer has no file", "warning")
    return m, fx.work(partial(read, path), name=("read", str(path)), on_done=partial(reloaded, force=force),
                      on_error=partial(failed, action="read"))


def reloaded(m: Editor, result: tuple[Path, str, Stamp], *, force: bool) -> Editor:
    path, text, seen = result
    i = m.index_of(path)
    if i is None or (m.buffers[i].editor.dirty and not force):  # closed, or typed in, while it was read
        return m
    buf = m.buffers[i]
    line = buf.editor.position[0] + 1
    editor = feed(buf.editor.load(text), f"{line}G").set(message=f'"{path.name}" read again')
    return m.with_buffer(i, buf.set(editor=editor, stamp=seen))


def go_to(m: Editor, line: int):
    """Move the current buffer's cursor to `line` (1-based) and give the editor the focus."""
    return m.with_editor(feed(m.current.editor, f"{max(1, line)}G")), editor_focus(m)


def ask_line(m: Editor):
    return m, fx.prompt("Go to line", placeholder=f"1-{m.current.editor.text.count(chr(10)) + 1}", on_submit=typed_line)


def typed_line(m: Editor, text: str):
    if not text.strip().isdigit():
        return m, fx.toast(f"not a line number: {text}", "warning")
    return go_to(m, int(text))


def switch_to(m: Editor, index: int):
    m = m.set(active=index)
    return m, editor_focus(m)


def step(m: Editor, delta: int):
    return switch_to(m, (m.active + delta) % len(m.buffers))


def no_files(m: Editor):
    return fx.toast("still indexing the project…" if m.files is None else f"no files in {m.root.name} yet")


def find_file(m: Editor):
    if not m.files:
        return m, no_files(m)
    items = [(name, str(m.root / name)) for name in m.files]
    return m, fx.find(items, on_pick=open_file, preview=preview, title=f"Open in {m.root.name}", boxed=True)


def preview(value: str):
    path = Path(value)
    text = head(path)
    return Code(text, language=language_of(path)) if text else Text("(no preview)", style="$muted")


def show_help(m: Editor):
    """A list that scrolls and filters: there are more keys than rows on a small terminal."""
    return m, fx.find([(keys, keys, what) for keys, what in KEYS], on_pick=close_help, title="Keys (Vim-like)")


def close_help(m: Editor, _keys: str) -> Editor:
    return m


# ---------------------------------------------------------------- closing


def close_buffer(m: Editor, index: int, *, then: Callable | None = None):
    """Close a buffer; one with unsaved changes asks first. `then(m, index=)` closes it (`drop` when left out)."""
    then = then or drop
    if m.buffers[index].editor.dirty:
        name = m.buffers[index].name
        return m, fx.confirm(f"{name} has unsaved changes. Close it anyway?", title="Close", yes="Close",
                          danger=True, on_yes=partial(then, index=index))
    return then(m, index=index)


def drop(m: Editor, index: int):
    rest = m.buffers[:index] + m.buffers[index + 1 :]
    if not rest:
        rest = (Buffer(mapped(ModalEditorState(rows=m.rows))),)
    active = min(m.active - (index < m.active), len(rest) - 1)
    return switch_to(m.set(buffers=rest), active)


# ---------------------------------------------------------------- saving


def save(m: Editor, target: str, *, force: bool = False, then: Callable | None = None):
    """`:w [path]`: only the buffer's own file or a path the user typed; another existing file needs a yes.
    `then(m, result)` runs once it is written, also after that yes (`written` when left out)."""
    then = then or written
    buf = m.current
    path = (m.root / target).resolve() if target else buf.path
    if path is None:
        return m, fx.toast("no file name: use :w <path>", "warning")
    if refused(m, path):
        return m, outside(m, path)
    if path.is_dir():
        return m, fx.toast(f"{path.name} is a folder", "error", "could not write")
    if path != buf.path and path.exists() and not force:
        return m.set(overwrite=str(path)), fx.confirm(f"Overwrite {path}?", title="File exists", danger=True,
                                                     on_yes=partial(overwrite, then=then))
    if path == buf.path and changed_outside(buf) and not force:
        return m.set(overwrite=str(path)), ask_overwrite([buf], partial(overwrite, then=then))
    return m, fx.work(partial(write, path, buf.editor.text), name=("write", str(path)), on_done=then,
                   on_error=partial(failed, action="write"))


def changed_outside(buf: Buffer) -> bool:
    """Another program wrote the file since it was read: saving would lose what it wrote."""
    now = stamp(buf.path) if buf.path else None
    return now is not None and now != buf.stamp


def ask_overwrite(stale: list[Buffer], on_yes: Callable):
    names = ", ".join(b.name for b in stale)
    return fx.confirm(f"{names} changed on disk since you opened it. Save yours over it? (:e! reads the new one)",
                      title="Changed on disk", yes="Overwrite", danger=True, on_yes=on_yes, on_no=not_written)


def not_written(m: Editor) -> Editor:
    return m.set(quit_after_write=False, overwrite="")


def overwrite(m: Editor, *, then: Callable):
    return save(m.set(overwrite=""), m.overwrite, force=True, then=then)


def save_all(m: Editor, *, force: bool = False):
    """Write every modified buffer that has a file; unnamed ones are left (and said)."""
    named = tuple((b.path, b.editor.text) for b in m.dirty if b.path is not None)
    unnamed = len(m.dirty) - len(named)
    if not named:
        note = "unnamed buffers need :w <path>" if unnamed else "nothing to save"
        return m.set(quit_after_write=False), fx.toast(note, "warning" if unnamed else "info")
    stale = [b for b in m.dirty if changed_outside(b)]
    if stale and not force:
        return m, ask_overwrite(stale, partial(save_all, force=True))
    return m, fx.work(partial(write_all, named), name="write all", on_done=all_written,
                   on_error=partial(failed, action="write"))


def mark_written(m: Editor, path: Path, text: str, seen: Stamp) -> Editor:
    """The buffer of that file (or the unnamed current one) is clean, unless it changed during the write. A new file
    joins the project's index, so the finder and the search know it."""
    name = m.shown(path)
    if m.files is not None and path.is_relative_to(m.root) and name not in m.files:
        m = m.set(files=(*m.files, name))
    i = m.index_of(path)
    i = m.active if i is None else i
    buf = m.buffers[i]
    if buf.path not in (None, path):  # a copy written elsewhere leaves the buffer as it was
        return m
    editor = buf.editor.set(dirty=buf.editor.dirty and buf.editor.text != text, message=f'"{path.name}" written')
    return m.with_buffer(i, buf.set(path=path, editor=editor, stamp=seen))


def written(m: Editor, result: tuple[Path, str, Stamp]):
    path, text, seen = result
    return mark_written(m, path, text, seen), fx.toast(f"written {m.shown(path)}", "success")


def written_and_left(m: Editor, result: tuple[Path, str, Stamp]):
    return leave(written(m, result)[0])


def all_written(m: Editor, results: tuple[tuple[Path, str, Stamp], ...]):
    for path, text, seen in results:
        m = mark_written(m, path, text, seen)
    if m.quit_after_write:
        return leave(m.set(quit_after_write=False), False)
    return m, fx.toast(f"{counted(len(results), 'file')} written", "success")


def failed(m: Editor, error: str, *, action: str):
    reason = error.partition(": ")[2] or error  # a job's error is "ValueError: the reason"
    return m.set(quit_after_write=False), fx.toast(reason, "error", f"could not {action}")


# ---------------------------------------------------------------- quitting


def leave(m: Editor, force: bool = False):
    """Quit; with unsaved changes the App asks first (`quit_question`), unless forced."""
    if force:
        raise Quit(m)
    return m, fx.quit  # a cmd keeps the model, so the question sees what was just written


def quit_question(m: Editor):
    """`App(confirm_quit=...)`: with unsaved changes, ask whether to save them first."""
    if not m.dirty:
        return None
    names = ", ".join(b.name for b in m.dirty)
    return fx.choose(f"Unsaved changes in {names}.", [SAVE_AND_QUIT, QUIT_ANYWAY, "Cancel"], title="Quit",
                     on_pick=quit_choice)


def quit_choice(m: Editor, choice: str):
    if choice == QUIT_ANYWAY:
        raise Quit(m)
    if choice == SAVE_AND_QUIT:
        return save_all(m.set(quit_after_write=True))
    return m


# ---------------------------------------------------------------- project search


def ask_search(m: Editor):
    if not m.files:
        return m, no_files(m)
    return m, fx.prompt("Search the project", text=m.query, placeholder="text to find", on_submit=search)


def search(m: Editor, pattern: str):
    if not pattern.strip():
        return m
    if not m.files:
        return m, no_files(m)
    return m.set(query=pattern), fx.work(partial(grep, m.root, m.files, pattern), name="grep", on_done=found)


def found(m: Editor, hits: tuple[Hit, ...]):
    if not hits:
        return m.set(results=False).fitted(), fx.toast(f"no match for {m.query!r}", "warning")
    m = m.set(hits=ListState(hits), results=True).fitted()
    return m, fx.focus("hits")


def jump(m: Editor, hit: Hit):
    return open_file(m, hit.file, hit.line)


def toggle_results(m: Editor):
    m = m.set(results=not m.results).fitted()
    return m, fx.focus("hits") if m.results else editor_focus(m)


# ---------------------------------------------------------------- file tree


def toggle_tree(m: Editor):
    if m.tree is not None:
        m = m.set(tree=None)
        return m, editor_focus(m)
    return m.set(tree=TreeState(file_roots(m.root))), fx.focus("tree")


def picked(m: Editor, node: TreeNode):
    return open_file(m, str(node.data))


# ---------------------------------------------------------------- undo history


def undo_steps(m: Editor) -> list[tuple[str, int]]:
    """(label, steps back) of each undo step, newest first, labeled by the first line it changes (as it was)."""
    buffer = m.current.editor.buffer
    steps = []
    for n in range(1, min(UNDO_LIMIT, len(buffer.undo_stack)) + 1):
        at = buffer.undo_stack[-1].edits[0].start
        buffer = buffer.undo()
        text = buffer.value
        start, end = line_bounds(text, at)
        sample = text[start:end].strip()[:40]
        count, line = text.count("\n") + 1, text.count("\n", 0, at) + 1
        steps.append((f"{n} back · {counted(count, 'line')} · line {line}: {sample}", n))
    return steps


def show_history(m: Editor):
    steps = undo_steps(m)
    if not steps:
        return m, fx.toast("nothing to undo")
    return m, fx.find(steps, on_pick=undo_to, title=f"Undo history of {m.current.name}")


def undo_to(m: Editor, steps: int):
    return m.with_editor(feed(m.current.editor, "u" * steps)), editor_focus(m)


# ---------------------------------------------------------------- ex commands


def run(m: Editor, cmd: EditorCommand):
    match cmd.name:
        case "w":
            return save(m, cmd.args)
        case "wa":
            return save_all(m)
        case "wq":
            return save(m, cmd.args, then=written_and_left)
        case "q" | "qa":
            return leave(m, cmd.bang)
        case "e" | "edit" if cmd.args:
            return open_file(m, cmd.args)
        case "e" | "edit" if cmd.bang:
            return reload(m, m.active, force=True)
        case "bn" | "bp":
            return step(m, 1 if cmd.name == "bn" else -1)
        case "bd":
            return close_buffer(m, m.active)
        case "grep" if cmd.args:
            return search(m, cmd.args)
        case "find":
            return find_file(m)
        case "help" | "h":
            return show_help(m)
        case "set" if cmd.args in ("rnu", "relativenumber", "nornu", "norelativenumber"):
            return m.set(relative=not cmd.args.startswith("no"))
        case "set" if cmd.args in ("wrap", "nowrap"):
            return m.set(wrap=cmd.args == "wrap")
    return m, fx.toast(USAGE.get(cmd.name, f"unknown command :{cmd.name}"), "warning")
