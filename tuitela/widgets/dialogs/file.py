"""File picker dialog: a filter field over a folder tree.

return m, pick_file(".", on_pick=open_file)      # open_file(m, path); on_cancel=fn for esc
                                                 # (a file dragged onto the terminal is picked right away)
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from ...core.drag import dropped_paths
from ...core.effects import Pop, Push, answer, dialog, focus
from ...core.keys import Key, Paste
from ...core.state import Field, Model
from ...core.update import Update
from ...layout.overlay import Modal
from ...layout.stack import row
from ...render.node import Node, Text
from ..data.finder import fuzzy_match
from ..data.list import List, ListState
from ..frame.breadcrumbs import Breadcrumbs
from ..frame.footer import Help
from ..input.field import Input
from .ask import confirm

MAX_ENTRIES = 500  # entries listed per folder (huge folders get cut off)
FILE_ROWS = 12
PAGE = 10
INDENT = 2
FILE_DIALOG_WIDTH = 72
MAX_CRUMBS = 4  # path parts shown (the last ones)
FILE_TAG = "file-item"  # the click targets of the rows: (FILE_TAG, index)
MOVES = {"up": -1, "down": 1, "pgup": -PAGE, "pgdn": PAGE}  # also while the field has the focus

Entry = tuple[Path, bool]  # (path, is folder)


def _folders_first(entry: Entry) -> tuple[bool, str]:
    return not entry[1], entry[0].name.lower()


def list_entries(path: Path, *, show_hidden: bool = False, only_dirs: bool = False) -> tuple[Entry, ...]:
    """Contents of a folder: folders first, then files, in alphabetical order.
    An unreadable folder returns (); symbolic links are not followed (they do not count as folders)."""
    found: list[Entry] = []
    try:
        with os.scandir(path) as it:
            for entry in it:
                if not show_hidden and entry.name.startswith("."):
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if is_dir or not only_dirs:
                    found.append((Path(entry.path), is_dir))
    except OSError:
        return ()
    found.sort(key=_folders_first)
    return tuple(found[:MAX_ENTRIES])


@dataclass(frozen=True)
class FileRow:
    path: Path
    is_dir: bool
    depth: int
    open: bool = False


class FilePick(Model):
    """The file dialog: the folder shown, the folders opened, the field (a filter; when saving, the file name)
    and the rows it shows."""

    root: Path
    show_hidden: bool = False
    only_dirs: bool = False
    save: bool = False
    listings: tuple = ()  # (folder, entries) of the folders listed so far
    expanded: frozenset = frozenset()
    field: Field = Field()
    query: str = ""  # the filter the rows follow (the field's text after its last change)
    rows: ListState = ListState()

    def _entries(self, path: Path) -> tuple[Entry, ...]:
        return dict(self.listings).get(path) or ()

    def _with_listing(self, path: Path) -> FilePick:
        if path in dict(self.listings):
            return self
        entries = list_entries(path, show_hidden=self.show_hidden, only_dirs=self.only_dirs)
        return self.set(listings=(*self.listings, (path, entries)))

    def at(self, root: Path) -> FilePick:
        """The tree started again at another folder."""
        field = self.field if self.save else Field()
        fresh = self.set(root=root, listings=(), expanded=frozenset(), field=field, query="")
        return fresh._with_listing(root).shown(0)

    def shown(self, index: int | None = None) -> FilePick:
        """The rows again (after a folder opened or the filter changed), the mark at `index` or where it was."""
        out: list[FileRow] = []

        def walk(path: Path, depth: int) -> None:
            for child, is_dir in self._entries(path):
                opened = child in self.expanded
                out.append(FileRow(child, is_dir, depth, opened))
                if is_dir and opened:
                    walk(child, depth + 1)

        walk(self.root, 0)
        query = "" if self.save else self.query
        rows = [r for r in out if fuzzy_match(query, r.path.name) is not None] if query else out
        return self.set(rows=ListState(tuple(rows), self.rows.index if index is None else index))

    def toggle(self, path: Path) -> FilePick:
        if path in self.expanded:
            return self.set(expanded=self.expanded - {path}).shown()
        return self._with_listing(path).set(expanded=self.expanded | {path}).shown()

    def folder(self) -> Path:
        """Target folder when saving: the marked folder, if open; otherwise the folder holding the marked item."""
        marked = self.rows.current
        if marked is None:
            return self.root
        return marked.path if marked.open else marked.path.parent


# ---------------------------------------------------------------- answers


def _activate(d: FilePick, marked: FileRow | None) -> Any:
    """enter on a row: a folder opens or closes, anything else is the answer."""
    if marked is None:
        return d
    if marked.is_dir and not d.only_dirs:
        return d.toggle(marked.path)
    return d, answer("pick", marked.path)


def _overwrite(d: FilePick, *, path: Path) -> tuple[FilePick, Pop]:
    return d, answer("pick", path)


def _save(d: FilePick) -> Any:
    name = d.field.value.strip()
    if not name or Path(name).name != name or name in (".", ".."):
        return d  # empty or with a path separator: not a file name
    path = d.folder() / name
    if path.is_dir():
        return d
    if path.exists():
        return d, confirm(f"{path.name} already exists. Overwrite it?", title="Save file", yes="Overwrite",
                          danger=True, on_yes=partial(_overwrite, path=path))
    return d, answer("pick", path)


def _dropped(d: FilePick, text: str) -> Any:
    """Files dragged onto the terminal (they arrive as a paste): a file is the answer, a folder becomes the root;
    when choosing a folder (`only_dirs`), a dropped folder is the answer. None: no existing path in `text`."""
    for path in dropped_paths(text):
        if path.is_dir() and not d.only_dirs:
            return d.at(path.resolve())
        if path.is_dir() == d.only_dirs:
            return d, answer("pick", path.resolve())
    return None


# ---------------------------------------------------------------- widget callbacks


def _typed(d: FilePick, text: str) -> Any:
    """The filter changed. A paste of dropped files (more than one letter at once) is a drop, not a filter."""
    added = len(text) - len(d.query)
    if added > 1:
        dropped = _dropped(d.set(field=Field(d.query)), text[d.field.cursor - added : d.field.cursor])
        if dropped is not None:
            return dropped
    return d.set(query=text).shown(0)


def _entered(d: FilePick) -> Any:
    return _save(d) if d.save else _activate(d, d.rows.current)


def _selected(d: FilePick, marked: FileRow) -> Any:
    """enter or a click on the marked row. Saving, a file gives its name to the field; a folder is where to save."""
    if not d.save:
        return _activate(d, marked)
    if marked.is_dir:
        return _save(d)
    return d.set(field=Field(marked.path.name)), focus("field")


def _crumb(d: FilePick, index: int) -> FilePick:
    hidden = max(0, len(d.root.parts) - MAX_CRUMBS)
    return d.at(Path(*d.root.parts[: hidden + index + 1]))


# ---------------------------------------------------------------- keys the widgets leave


def _moved(d: FilePick, key: Key) -> FilePick:
    return d.set(rows=d.rows.move(MOVES[key.name]))


def _side(d: FilePick, key: Key) -> FilePick:
    """→ opens the marked folder; ← closes it."""
    marked = d.rows.current
    if marked is not None and marked.is_dir and marked.open != (key.name == "right"):
        return d.toggle(marked.path)
    return d


def _up(d: FilePick) -> FilePick:
    return d.at(d.root.parent)


def _pasted(d: FilePick, paste: Paste) -> Any:
    dropped = None if d.save else _dropped(d, paste.text)  # saving, a dropped file must not skip the overwrite check
    if dropped is not None:
        return dropped
    field = d.field.handle(paste)
    return d.set(field=field, query="" if d.save else field.value).shown(0)


_UPDATE = Update()
_UPDATE.key(*MOVES)(_moved)
_UPDATE.key("left", "right")(_side)
_UPDATE.key("backspace")(_up)
_UPDATE.on(Paste)(_pasted)


# ---------------------------------------------------------------- view


def _label(r: FileRow) -> Text:
    indent = " " * (INDENT * r.depth)
    if r.is_dir:
        return Text(indent, ("▾ " if r.open else "▸ ", "$primary"), (r.path.name + "/", "bold"), wrap=False)
    return Text(indent + "  ", r.path.name, wrap=False)


def _footer(d: FilePick) -> list[Node]:
    if not d.save:
        return [Help([("enter", "pick/open"), ("tab", "folders: ←/→ close/open, ⌫ up"), ("esc", "cancel")],
                     wrap=False)]
    return [Text(("save to ", "$muted"), f"{d.folder().name}/", wrap=False),
            Help([("enter", "save"), ("↑/↓", "folder"), ("tab", "folders: ←/→ close/open"), ("esc", "cancel")],
                 wrap=False)]


def _view(d: FilePick) -> Modal:
    empty = "nothing found" if d.query and not d.save else "empty folder or no permission"
    rows = List(d.rows, render=_label, on_select=_selected, marker=" ", empty=empty,
                height=max(1, min(len(d.rows), FILE_ROWS)), id=FILE_TAG)
    title = "Save file" if d.save else "Choose folder" if d.only_dirs else "Open file"
    return Modal(
        Breadcrumbs(d.root.parts[-MAX_CRUMBS:], on_pick=_crumb),
        row(Text("› ", style="$primary"),
            Input(d.field, placeholder="file name…" if d.save else "filter…", grow=1,
                  on_change=None if d.save else _typed, on_submit=_entered)),
        Text(""),
        rows,
        Text(""),
        *_footer(d),
        title=title,
        width=FILE_DIALOG_WIDTH,
    )


def pick_file(start: str | Path = ".", *, on_pick: Callable | None = None, on_cancel: Callable | None = None,
              show_hidden: bool = False, only_dirs: bool = False, save: bool = False, name: str = "") -> Push:
    """Folder tree starting at `start`; type to filter. Calls `on_pick(model, path)` or `on_cancel(model)`.

    The field has the focus: typing filters, ↑/↓ move in the tree, enter opens the marked folder or picks.
    tab moves the focus to the tree, where ←/→ close and open folders and ⌫ goes up a folder.
    With `save=True` the field is the file name (starts as `name`) and the target is the marked folder when it is
    open (else the folder holding the marked item); picking a file in the tree copies its name. If the file
    already exists, it asks for confirmation before replying. The dialog writes nothing: the app does the saving.
    """
    root = Path(start).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"pick_file: {str(root)!r} is not a folder")
    if save and only_dirs:
        raise ValueError("pick_file: save=True and only_dirs=True do not go together")
    model = FilePick(root, show_hidden, only_dirs, save, field=Field(name)).at(root)
    return dialog(model, _view, _UPDATE, focus="field", on_pick=on_pick, on_cancel=on_cancel)
