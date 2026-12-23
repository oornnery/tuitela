"""The editor's model: open buffers, the file tree, the project search and the view options."""

from __future__ import annotations

from functools import partial
from pathlib import Path

from tuitela import ListState, Model, TreeState
from tuitela.widgets.editor.modal import ModalEditorState, feed

CHROME_ROWS = 4  # the header and the tab line (2) over the text, the status line under it
RESULTS_ROWS = 8  # height of the search results panel (with its border)


class Hit(Model):
    """A line found by the project search."""

    file: str  # relative to the project root
    line: int  # 1-based
    text: str


class Buffer(Model):
    editor: ModalEditorState
    path: Path | None = None
    stamp: tuple[int, int] | None = None  # of the file when it was last read or written

    @property
    def name(self) -> str:
        return self.path.name if self.path else "[new]"


LEADER = " "  # space starts the app's own keys; while it waits for the next one, the view lists them
# (the key after space, what the menu says, the ex command it types)
MENU = (("f", "Find a file", "find"), ("w", "Write the buffer", "w"), ("W", "Write every buffer", "wa"),
        ("n", "Next buffer", "bn"), ("p", "Previous buffer", "bp"), ("d", "Close the buffer", "bd"),
        ("h", "Every key", "help"), ("q", "Quit", "q"))


def mapped(editor: ModalEditorState) -> ModalEditorState:
    """The app's own normal-mode keys: each one types an ex command `run` acts on."""
    for key, _, command in MENU:
        editor = editor.map(LEADER + key, partial(feed, keys=f":{command}<enter>"))
    return editor.map("gt", partial(feed, keys=":bn<enter>")).map("gT", partial(feed, keys=":bp<enter>"))


class Editor(Model):
    root: Path = Path.cwd()
    buffers: tuple[Buffer, ...] = (Buffer(mapped(ModalEditorState())),)
    active: int = 0
    files: tuple[str, ...] | None = None  # the project index for the finder and the search (None: not ready yet)
    height: int = 24  # terminal rows (from Resize)
    tree: TreeState | None = None  # the file tree, while the sidebar is open
    hits: ListState = ListState()  # results of the project search
    query: str = ""  # what was searched
    results: bool = False  # the results panel is open
    relative: bool = False  # relative line numbers
    wrap: bool = False  # long lines soft-wrap instead of scrolling sideways
    quit_after_write: bool = False
    confined: bool = False  # opens and writes only inside `root`, links followed (the chat example)
    overwrite: str = ""  # the existing file `:w <path>` asked to replace

    @property
    def current(self) -> Buffer:
        return self.buffers[self.active]

    @property
    def dirty(self) -> tuple[Buffer, ...]:
        return tuple(b for b in self.buffers if b.editor.dirty)

    @property
    def rows(self) -> int:
        """Text rows the editor gets on screen."""
        return max(1, self.height - CHROME_ROWS - (RESULTS_ROWS if self.results else 0))

    @property
    def focus_path(self) -> str:
        """Where `focus(...)` finds the current buffer's editor."""
        return f"buffers.{self.active}.editor"

    def with_buffer(self, i: int, buffer: Buffer) -> Editor:
        return self.set(buffers=(*self.buffers[:i], buffer, *self.buffers[i + 1 :]))

    def with_current(self, buffer: Buffer) -> Editor:
        return self.with_buffer(self.active, buffer)

    def with_editor(self, editor: ModalEditorState) -> Editor:
        return self.with_current(self.current.set(editor=editor))

    def fitted(self) -> Editor:
        """Every buffer's editor knows how many rows it shows (for ctrl+d, H, M, L)."""
        rows = self.rows
        return self.set(buffers=tuple(b.set(editor=b.editor.set(rows=rows)) for b in self.buffers))

    def index_of(self, path: Path) -> int | None:
        return next((i for i, b in enumerate(self.buffers) if b.path == path), None)

    def shown(self, path: Path) -> str:
        """A path as the user reads it: relative to the project when it is inside."""
        return str(path.relative_to(self.root)) if path.is_relative_to(self.root) else str(path)
