"""A small modal (Vim-like) editor: buffers, syntax highlighting, a fuzzy file finder and safe saving.

    uv run python examples/editor.py [file]

Keys: the Vim-like keymap of `tuitela.widgets.modal_editor` (normal, insert, visual, ":" commands), plus
space f or ctrl+p (find a file), gt/gT or :bn/:bp (next/previous buffer), :e path, :w [path], :q, :q!, :wq,
:help or f1 (this list). Reads and writes run in background jobs; a write goes to a temporary file that
then replaces the target, so a crash never leaves half a file. Writing over another existing file asks first.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from tuitela import (
    App,
    Click,
    Confirmed,
    Help,
    Key,
    Model,
    Paste,
    Resize,
    Scroll,
    Tabs,
    Text,
    Update,
    WorkDone,
    WorkFailed,
    alert,
    col,
    confirm,
    quit,
    row,
    spacer,
    toast,
    work,
)
from tuitela.core.effects import Picked
from tuitela.core.worker import Work
from tuitela.widgets.finder import find
from tuitela.widgets.modal_editor import EditorCommand, ModalEditor, ModalEditorState, feed

ROOT = Path.cwd()
SKIP = {"__pycache__", "node_modules", ".venv", ".git", "dist", "build"}
MAX_FILES = 20_000  # files the finder indexes
MAX_BYTES = 5_000_000  # larger files are not opened
CHROME_ROWS = 4  # header, tab line (2) and status line around the text
LANGUAGES = {".py": "python", ".js": "javascript", ".ts": "javascript", ".rs": "rust", ".go": "go",
             ".sh": "bash", ".json": "json", ".toml": "toml", ".c": "c", ".h": "c"}
KEYS = (("i a I A o O", "insert"), ("esc", "back to normal"), ("h j k l w b e 0 ^ $", "move"),
        ("gg G { } % f t ; ,", "jump"), ("d c y + motion", "operators (dd cc yy)"), ("iw aw i\" i( i{", "objects"),
        ("x r J ~ p P >> <<", "edit"), ("u ctrl+r .", "undo, redo, repeat"), ("v V", "visual"),
        ("/ ? n N *", "search"), ("space f, ctrl+p", "find a file"), ("gt gT :bn :bp", "buffers"),
        (":e :w :q :q! :wq", "files"), (":s/a/b/g :%s :noh", "replace"))


class Buffer(Model):
    path: Path | None = None
    editor: ModalEditorState = ModalEditorState(id="editor")


def mapped(editor: ModalEditorState) -> ModalEditorState:
    """The app's own normal-mode keys: each one types an ex command the update below acts on."""
    return (editor.map(" f", lambda s: feed(s, ":find<enter>")).map("gt", lambda s: feed(s, ":bn<enter>"))
            .map("gT", lambda s: feed(s, ":bp<enter>")))


class Editor(Model):
    buffers: tuple[Buffer, ...] = (Buffer(editor=mapped(ModalEditorState(id="editor"))),)
    active: int = 0
    files: tuple[str, ...] = ()
    rows: int = 20
    quit_after_write: bool = False
    overwrite: str = ""  # the existing file `:w <path>` asked to replace

    @property
    def current(self) -> Buffer:
        return self.buffers[self.active]

    def with_buffer(self, i: int, buffer: Buffer) -> Editor:
        return self.set(buffers=(*self.buffers[:i], buffer, *self.buffers[i + 1 :]))

    def with_current(self, buffer: Buffer) -> Editor:
        return self.with_buffer(self.active, buffer)


# ---------------------------------------------------------------- files (run in background jobs)


def scan() -> tuple[str, ...]:
    found: list[str] = []
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP)
        found += [os.path.relpath(os.path.join(folder, n), ROOT) for n in sorted(names) if not n.startswith(".")]
        if len(found) >= MAX_FILES:
            break
    return tuple(found[:MAX_FILES])


def read(path: Path) -> tuple[Path, str]:
    """The text of a UTF-8 file; refuses binary, huge or undecodable files with a clear error."""
    if path.exists() and path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name} is larger than {MAX_BYTES // 1_000_000} MB")
    data = path.read_bytes() if path.exists() else b""
    if b"\0" in data:
        raise ValueError(f"{path.name} looks like a binary file")
    return path, data.decode("utf-8")


def write(path: Path, text: str) -> tuple[Path, str]:
    """Atomic write: a temporary file in the same folder, flushed to disk, then renamed over the target."""
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        if path.exists():
            os.chmod(temp, path.stat().st_mode & 0o7777)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return path, text


# ---------------------------------------------------------------- commands


def open_file(m: Editor, name: str):
    path = (ROOT / name).resolve()
    known = next((i for i, b in enumerate(m.buffers) if b.path == path), None)
    if known is not None:
        return m.set(active=known)
    return m, work(lambda: read(path), name=("read", str(path)))


def save(m: Editor, target: str, *, force: bool = False):
    """`:w [path]`: only the buffer's own file or a path the user typed; another existing file needs a yes."""
    buf = m.current
    path = (ROOT / target).resolve() if target else buf.path
    if path is None:
        return m, toast("no file name: use :w <path>", "warning")
    if path != buf.path and path.exists() and not force:
        return m.set(overwrite=str(path)), confirm(f"Overwrite {path}?", title="File exists", tag="overwrite",
                                                     danger=True)
    if path.is_dir():
        return m, toast(f"{path} is a folder", "error")
    text = buf.editor.text
    return m, work(lambda: write(path, text), name=("write", str(path)))


def leave(m: Editor, force: bool):
    modified = [b for b in m.buffers if b.editor.dirty]
    if modified and not force:
        names = ", ".join(b.path.name if b.path else "[new]" for b in modified)
        return m.with_current(m.current.set(editor=m.current.editor.set(message=f"unsaved: {names} (:q! quits)")))
    quit()
    return m


def run(m: Editor, cmd: EditorCommand):
    match cmd.name:
        case "w":
            return save(m, cmd.args)
        case "wq":
            saved, effect = save(m, cmd.args)
            return (saved.set(quit_after_write=True), effect) if isinstance(effect, Work) else (saved, effect)
        case "q" | "qa":
            return leave(m, cmd.bang)
        case "e" | "edit" if cmd.args:
            return open_file(m, cmd.args)
        case "bn" | "bp":
            return m.set(active=(m.active + (1 if cmd.name == "bn" else -1)) % len(m.buffers))
        case "find":
            return find_file(m)
        case "help" | "h":
            return show_help(m)
    return m, toast(f"unknown command :{cmd.name}", "warning")


# ---------------------------------------------------------------- update

update = Update()


@update.on((Key, Paste, Click, Scroll))
def edit(m: Editor, msg):
    editor = m.current.editor
    if not editor.handles(msg):
        return None
    edited = editor.handle(msg)  # `edited.request` is what `editor.command(msg)` reports
    m = m.with_current(m.current.set(editor=edited))
    return m if edited.request is None else run(m, edited.request)


@update.key("ctrl+p", help="find a file")
def find_file(m: Editor):
    if not m.files:
        return m, toast("still indexing the project…")
    return m, find(m.files, tag="open", title=f"Open in {ROOT.name}")


@update.key("f1", help="keys")
def show_help(m: Editor):
    return m, alert(Help(KEYS), title="Keys (Vim-like)", width=70)


@update.on(Picked, tag="open")
def picked(m: Editor, msg: Picked):
    return open_file(m, msg.value)


@update.on(Confirmed, tag="overwrite")
def overwrite(m: Editor):
    return save(m.set(overwrite=""), m.overwrite, force=True)


@update.on(WorkDone, name="scan")
def scanned(m: Editor, msg: WorkDone) -> Editor:
    return m.set(files=msg.result)


@update.on(WorkDone, name=("read", str))
def opened(m: Editor, msg: WorkDone) -> Editor:
    path, text = msg.result
    editor = mapped(ModalEditorState(id="editor", rows=m.rows)).load(text)
    fresh = Buffer(path, editor.set(message=f'"{path.name}" {text.count(chr(10)) + 1}L'))
    first = m.current
    if first.path is None and not first.editor.dirty and not first.editor.text:  # the empty start buffer
        return m.with_current(fresh)
    return m.set(buffers=(*m.buffers, fresh), active=len(m.buffers))


@update.on(WorkDone, name=("write", str))
def written(m: Editor, msg: WorkDone):
    """The buffer of that file (or the unnamed current one) is clean, unless it changed during the write."""
    path, text = msg.result
    i = next((i for i, b in enumerate(m.buffers) if b.path == path), m.active)
    buf = m.buffers[i]
    if buf.path in (None, path):  # a copy written elsewhere leaves the buffer as it was
        editor = buf.editor.set(dirty=buf.editor.dirty and buf.editor.text != text, message=f'"{path.name}" written')
        m = m.with_buffer(i, buf.set(path=path, editor=editor))
    if m.quit_after_write:
        return leave(m.set(quit_after_write=False), False)
    return m, toast(f"written {path}", "success")


@update.on(WorkFailed)
def failed(m: Editor, msg: WorkFailed):
    action = msg.name[0] if isinstance(msg.name, tuple) else msg.name
    return m.set(quit_after_write=False), toast(msg.error, "error", f"could not {action}")


@update.on(Resize)
def resized(m: Editor, msg: Resize) -> Editor:
    rows = max(1, msg.height - CHROME_ROWS)
    return m.set(rows=rows, buffers=tuple(b.set(editor=b.editor.set(rows=rows)) for b in m.buffers))


# ---------------------------------------------------------------- view


def label(buf: Buffer) -> str:
    return (buf.path.name if buf.path else "[new]") + (" +" if buf.editor.dirty else "")


def view(m: Editor):
    buf = m.current
    name = (str(buf.path.relative_to(ROOT)) if buf.path.is_relative_to(ROOT) else str(buf.path)) if buf.path \
        else "[new file]"
    header = row(Text(" tuitela edit ", style="bold $bg on $primary"), Text(f" {name}", style="bold", wrap=False),
                 Text(" [modified]" if buf.editor.dirty else "", style="$warning", wrap=False), spacer(),
                 Text(":help for keys ", style="$muted", wrap=False))
    language = LANGUAGES.get(buf.path.suffix) if buf.path else None
    return col(header, Tabs([label(b) for b in m.buffers], m.active),
               ModalEditor(buf.editor, language=language, grow=1))


def main() -> None:
    init = [work(scan, name="scan")]
    if len(sys.argv) > 1:
        path = Path(sys.argv[1]).resolve()
        init.append(work(lambda: read(path), name=("read", str(path))))
    App(Editor(), update, view, init=init).run()


if __name__ == "__main__":
    main()
