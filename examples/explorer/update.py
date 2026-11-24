"""The explorer's keys and callbacks."""

from __future__ import annotations

import os
import shlex
from functools import partial
from pathlib import Path

from explorer import files
from explorer.files import SORTS, folder_size, folders_of, is_folder, key_of, listing, scan
from explorer.preview import preview_key
from explorer.state import Explorer, marked_at, relisted, revealed, settled
from tuitela import Field, Key, Resize, Update, confirm, copy, find, focus, palette, prompt, run, toast, work

MAX_MATCHES = 500  # search results shown in the tree
EXPAND_LIMIT = 200  # folders "expand all" opens, breadth first

EDITOR_MISSING = 127  # the shell's code for a command not found

update = Update()


@update.on(Resize)
def resized(m: Explorer, msg: Resize) -> Explorer:
    return m.set(width=msg.width)


# ---------------------------------------------------------------- search


def searched(m: Explorer, text: str) -> Explorer:
    """Filter by name inside every folder (once the scan is done) and open the folders with matches."""
    before = m.tree.expanded if m.before is None else m.before
    text = text.lower()
    if not text:
        return relisted(m.set(shown=None, before=None), expanded=before, index=0)
    if m.files is None:
        return m.set(before=before)
    matches = [f for f in m.files if text in os.path.basename(f).lower()][:MAX_MATCHES]
    holders = set().union(*map(folders_of, matches)) if matches else set()
    return relisted(m.set(shown=frozenset(holders | set(matches)), before=before), expanded=before | holders, index=0)


def scanning(m: Explorer):
    return work(partial(scan, m.root, m.hidden), name="scan", on_done=scanned)


def scanned(m: Explorer, found: tuple[str, ...]):
    ready = searched(m.set(files=found, finder_wanted=False), m.query.value)
    return (ready, open_finder(ready)[1]) if m.finder_wanted else ready


def end_search(m: Explorer):
    return m.set(searching=False), focus("tree")


def cleared(m: Explorer) -> Explorer:
    return searched(m, "").set(searching=False, query=Field()) if m.shown is not None or m.query.value else m


def clear_search(m: Explorer):
    return cleared(m), focus("tree")


@update.key("/", help="search")
def start_search(m: Explorer):
    started = m.set(searching=True)
    return (started, [scanning(m), focus("query")]) if m.files is None else (started, focus("query"))


@update.key("ctrl+f", help="find")
def open_finder(m: Explorer):
    if m.files is None:
        return m.set(finder_wanted=True), [scanning(m), toast("indexing files…", title="Finder")]
    return m, find(m.files, on_pick=reveal, title=f"Find in {m.root.name}", preview=partial(preview_key, m.root))


def reveal(m: Explorer, key: str) -> Explorer:
    return revealed(cleared(m), key)


# ---------------------------------------------------------------- tree


@update.key("+", "-", help="expand/collapse")
def expand_or_collapse(m: Explorer, key: Key) -> Explorer:
    return expand_all(m) if key.name == "+" else m.set(tree=m.tree.set(expanded=frozenset(), index=0))


def expand_all(m: Explorer) -> Explorer:
    """Open folders breadth first, up to EXPAND_LIMIT, so a huge tree cannot freeze the app."""
    opened, queue = set(m.tree.expanded), [m.root]
    while queue and len(opened) < EXPAND_LIMIT:
        subfolders = [p for p in listing(queue.pop(0), m.hidden) if is_folder(p)]
        opened |= {key_of(m.root, p) for p in subfolders[: EXPAND_LIMIT - len(opened)]}
        queue += subfolders
    return m.set(tree=settled(m.tree.set(expanded=frozenset(opened))))


@update.key(".", help="hidden")
def toggle_hidden(m: Explorer):
    shown = relisted(m.set(hidden=not m.hidden, files=None))  # the search index changes with it
    return shown, toast("hidden entries shown" if shown.hidden else "hidden entries left out")


@update.key("o", help="sort")
def next_sort(m: Explorer):
    shown = relisted(m.set(sort=(m.sort + 1) % len(SORTS)))
    return marked_at(shown, m.key), toast(f"sorted by {SORTS[shown.sort]}", title="Sort")


def crumb(m: Explorer, i: int) -> Explorer:
    """Clicking a part of the path marks that folder."""
    parts = m.path.relative_to(m.root).parts[:i]
    return marked_at(m, str(Path(*parts)) if parts else None)


# ---------------------------------------------------------------- bookmarks and the clipboard


@update.key("c", help="copy")
def copy_path(m: Explorer):
    path = str(m.path)
    return m, [copy(path), toast(path, "success", "Path copied")]


@update.key("e", help="edit", when="on_file")
def edit(m: Explorer):
    """Open the marked file in $EDITOR (vi without one); the explorer gives the terminal back meanwhile."""
    editor = shlex.split(os.environ.get("EDITOR", "")) or ["vi"]
    return m, run([*editor, str(m.path)], on_done=edited)


def edited(m: Explorer, code: int | None):
    if code is None:  # headless: nothing ran
        return m
    if code == EDITOR_MISSING:
        return m, toast("set $EDITOR to open files", "error", "No editor")
    return relisted(m)  # the file may have changed: fresh preview and sizes


@update.key("b", help="bookmark", when="marked")
def toggle_bookmark(m: Explorer):
    key = m.key
    if key in m.bookmarks:
        return m.set(bookmarks=tuple(b for b in m.bookmarks if b != key)), toast(f"{key} removed", title="Bookmarks")
    return m.set(bookmarks=(*m.bookmarks, key)), toast(f"{key} added", "success", "Bookmarks")


@update.key("'", help="bookmarks")
def open_bookmarks(m: Explorer):
    if not m.bookmarks:
        return m, toast("none yet: b adds the marked entry", title="Bookmarks")
    return m, palette(m.bookmarks, title="Bookmarks", on_pick=reveal)


# ---------------------------------------------------------------- sizes


@update.key("S", help="size", when="on_folder")
def measure(m: Explorer):
    key = m.key
    return m.set(sizing=key), work(partial(folder_size, m.root, key), name="size", on_done=sized, on_error=unsized)


def sized(m: Explorer, result: tuple[str, int]) -> Explorer:
    key, size = result
    return m.set(sizes=(*(s for s in m.sizes if s[0] != key), (key, size)), sizing=None)


def unsized(m: Explorer, error: str):
    return m.set(sizing=None), toast(error, "error", "Could not measure")


# ---------------------------------------------------------------- create, rename, delete (inside the root only)


def changed(m: Explorer, key: str | None, message: str):
    """After a change on disk: list again, mark `key`, forget the search index and the sizes (both are stale)."""
    shown = relisted(m.set(files=None, sizes=(), target=None))
    return (revealed(shown, key) if key else shown), toast(message, "success")


def refused(m: Explorer, action: str, error: Exception):
    return m.set(target=None), toast(str(error.strerror if isinstance(error, OSError) and error.strerror else error),
                                     "error", f"Could not {action}")


@update.key("n", help="new")
def ask_new(m: Explorer):
    folder = key_of(m.root, m.folder) if m.folder != m.root else "."
    return m.set(target=folder), prompt(f"New entry in {m.folder.name}/ (end with / for a folder)", title="New",
                                        placeholder="name or folder/", on_submit=create)


def create(m: Explorer, name: str):
    try:
        path = files.create(m.root, m.root / (m.target or "."), name)
    except (OSError, ValueError) as e:
        return refused(m, "create", e)
    return changed(m, key_of(m.root, path), f"{path.name} created")


@update.key("r", help="rename", when="marked")
def ask_rename(m: Explorer):
    return m.set(target=m.key), prompt(f"Rename {m.path.name} to", title="Rename", value=m.path.name, on_submit=renamed)


def renamed(m: Explorer, name: str):
    if m.target is None or name.strip() == Path(m.target).name:
        return m.set(target=None)
    try:
        path = files.rename(m.root, m.root / m.target, name)
    except (OSError, ValueError) as e:
        return refused(m, "rename", e)
    return changed(m, key_of(m.root, path), f"renamed to {path.name}")


@update.key("d", help="delete", when="marked")
def ask_delete(m: Explorer):
    path = m.path
    what = f"the folder {path.name} and everything in it" if is_folder(path) else path.name
    return m.set(target=m.key), confirm(f"Delete {what}? This cannot be undone.", title="Delete", yes="Delete",
                                        danger=True, on_yes=deleted, on_no=kept)


def deleted(m: Explorer):
    if m.target is None:
        return m
    try:
        files.delete(m.root, m.root / m.target)
    except (OSError, ValueError) as e:
        return refused(m, "delete", e)
    return changed(m, None, f"{Path(m.target).name} deleted")


def kept(m: Explorer) -> Explorer:
    return m.set(target=None)
