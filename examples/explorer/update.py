"""The explorer's keys and callbacks."""

from __future__ import annotations

import os
import shlex
from functools import partial
from pathlib import Path

from explorer import files
from explorer.files import SORTS, folder_size, folders_of, is_folder, key_of, listing, scan
from explorer.preview import message, preview, preview_key
from explorer.state import Explorer, marked_at, relisted, revealed, settled
from tuitela import Field, Update, fx

MAX_MATCHES = 500  # search results shown in the tree
EXPAND_LIMIT = 200  # folders "expand all" opens, breadth first

DISK_LOOK = 1.0  # seconds until the preview follows a change made by another program
EDITOR_MISSING = 127  # the shell's code for a command not found

update = Update()


# ---------------------------------------------------------------- preview


def previewed(result):
    """An action's result (a model, or (model, cmds)), plus the job that previews the marked entry when that changed:
    the mark moved (the tree calls it from `on_move`), the listing changed, or the entry itself did. The model stays
    as it is (the view shows "loading…" while the preview is stale): a burst of arrow keys then builds one frame."""
    m, cmd = result if isinstance(result, tuple) else (result, [])
    if not m.preview_stale:
        return result
    stamp = m.stamp
    job = partial(stamped_preview, stamp, m.root, m.path, m.hidden)  # in a job: reading files never blocks the view
    failed = partial(preview_failed, stamp=stamp)
    preview = fx.work(job, name="preview", on_done=preview_built, on_error=failed)  # a new one replaces it
    return m, [*(cmd if isinstance(cmd, list) else [cmd]), preview]


@update.every(DISK_LOOK, when="previewed")
def look_again(m: Explorer):
    """Asks once for each change: a slow preview is not started over every second. The disk is read here and not in
    `when`, which the App looks at only after a message."""
    return previewed(m.set(looked=m.stamp)) if m.changed_on_disk else m


def stamped_preview(stamp: tuple, root: Path, path: Path, hidden: bool) -> tuple:
    return stamp, preview(root, path, hidden)


def preview_built(m: Explorer, result: tuple) -> Explorer:
    stamp, node = result
    return m.set(preview=node, previewed=stamp) if stamp == m.stamp else m  # the mark moved on meanwhile


def preview_failed(m: Explorer, error: str, *, stamp: tuple) -> Explorer:
    return preview_built(m, (stamp, message(f"no preview: {error}", "$error")))


# ---------------------------------------------------------------- search


def searched(m: Explorer, text: str):
    return previewed(filtered(m, text))


def filtered(m: Explorer, text: str) -> Explorer:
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
    return fx.work(partial(scan, m.root, m.hidden), name="scan", on_done=scanned)


def rescanned(m: Explorer):
    """The search index is stale: a search in use gets a new one now, otherwise the next search builds it."""
    stale = relisted(m.set(files=None))
    return stale, [scanning(stale)] if m.searching or m.query.value else []


def scanned(m: Explorer, found: tuple[str, ...]):
    ready = filtered(m.set(files=found, finder_wanted=False), m.query.value)
    if m.shown is not None:  # a search that was already filtering: only its index is new
        ready = marked_at(ready, m.key)
    return previewed((ready, open_finder(ready)[1]) if m.finder_wanted else ready)


def end_search(m: Explorer):
    return m.set(searching=False), fx.focus_back()


def cleared(m: Explorer) -> Explorer:
    return filtered(m, "").set(searching=False, query=Field()) if m.shown is not None or m.query.value else m


def clear_search(m: Explorer):
    return previewed((cleared(m), fx.focus_back()))


@update.key("/", help="search")
def start_search(m: Explorer):
    started = m.set(searching=True)
    return (started, [scanning(m), fx.focus("query")]) if m.files is None else (started, fx.focus("query"))


@update.key("ctrl+f", help="find")
def open_finder(m: Explorer):
    if m.files is None:
        return m.set(finder_wanted=True), [scanning(m), fx.toast("indexing files…", title="Finder")]
    return m, fx.find(m.files, on_pick=reveal, title=f"Find in {m.root.name}", preview=partial(preview_key, m.root))


def reveal(m: Explorer, key: str):
    return previewed(revealed(cleared(m), key))


# ---------------------------------------------------------------- tree


@update.key("-", help="close every folder")
def collapse_all(m: Explorer):
    return previewed(m.set(tree=m.tree.set(expanded=frozenset(), index=0)))


@update.key("+", help="open every folder")
def expand(m: Explorer):
    return previewed(expand_all(m))


def expand_all(m: Explorer) -> Explorer:
    """Open folders breadth first, up to EXPAND_LIMIT, so a huge tree cannot freeze the app."""
    opened, queue = set(m.tree.expanded), [m.root]
    while queue and len(opened) < EXPAND_LIMIT:
        subfolders = [p for p in listing(queue.pop(0), m.hidden) if is_folder(p)]
        opened |= {key_of(m.root, p) for p in subfolders[: EXPAND_LIMIT - len(opened)]}
        queue += subfolders
    return m.set(tree=settled(m.tree.set(expanded=frozenset(opened))))


@update.key("f5", help="read the folders again")
def reload(m: Explorer):
    """Another program may have changed them: the search index and the measured sizes are stale too."""
    shown, scan_again = rescanned(m.set(sizes=()))
    return previewed((marked_at(shown, m.key), scan_again))


@update.key(".", help="show/hide hidden entries")
def toggle_hidden(m: Explorer):
    shown, scan_again = rescanned(m.set(hidden=not m.hidden))
    return previewed((shown, [*scan_again, fx.toast("hidden entries " + ("shown" if shown.hidden else "left out"))]))


@update.key("o", help="next sort order")
def next_sort(m: Explorer):
    shown = relisted(m.set(sort=(m.sort + 1) % len(SORTS)))
    return marked_at(shown, m.key), fx.toast(f"sorted by {SORTS[shown.sort]}", title="Sort")


def crumb(m: Explorer, i: int):
    """Clicking a part of the path marks that folder."""
    parts = m.path.relative_to(m.root).parts[:i]
    return previewed(marked_at(m, "/".join(parts) or None))  # keys use "/" on every system


# ---------------------------------------------------------------- bookmarks and the clipboard


@update.key("c", help="copy the path")
def copy_path(m: Explorer):
    path = str(m.path)
    return m, [fx.copy(path), fx.toast(path, "success", "Path copied")]


@update.key("e", help="edit in $EDITOR", when="on_file")
def edit(m: Explorer):
    """Open the marked file in $EDITOR (vi without one); the explorer gives the terminal back meanwhile."""
    editor = shlex.split(os.environ.get("EDITOR", "")) or ["vi"]
    return m, fx.run([*editor, str(m.path)], on_done=edited)


def edited(m: Explorer, code: int | None):
    if code is None:  # headless: nothing ran
        return m
    if code == EDITOR_MISSING:
        return m, fx.toast("set $EDITOR to open files", "error", "No editor")
    return previewed(relisted(m))  # the file may have changed: fresh preview and sizes


@update.key("b", help="bookmark", when="marked")
def toggle_bookmark(m: Explorer):
    key = m.key
    if key in m.bookmarks:
        return m.set(bookmarks=tuple(b for b in m.bookmarks if b != key)), fx.toast(f"{key} removed", title="Bookmarks")
    return m.set(bookmarks=(*m.bookmarks, key)), fx.toast(f"{key} added", "success", "Bookmarks")


@update.key("'", help="bookmarks")
def open_bookmarks(m: Explorer):
    if not m.bookmarks:
        return m, fx.toast("none yet: b adds the marked entry", title="Bookmarks")
    return m, fx.find(m.bookmarks, title="Bookmarks", on_pick=reveal)


# ---------------------------------------------------------------- sizes


@update.key("S", help="measure the folder", when="on_folder")
def measure(m: Explorer):
    key = m.key
    if key is None:
        return m
    return m.set(sizing=key), fx.work(partial(folder_size, m.root, key), name="size", on_done=sized, on_error=unsized)


def sized(m: Explorer, result: tuple[str, int]) -> Explorer:
    key, size = result
    return m.set(sizes=(*(s for s in m.sizes if s[0] != key), (key, size)), sizing=None)


def unsized(m: Explorer, error: str):
    return m.set(sizing=None), fx.toast(error, "error", "Could not measure")


# ---------------------------------------------------------------- create, rename, delete (inside the root only)


def changed(m: Explorer, key: str | None, message: str):
    """After a change on disk: list again, mark `key`, forget the search index and the sizes (both are stale)."""
    shown = relisted(m.set(files=None, sizes=()))
    return previewed(((revealed(shown, key) if key else shown), fx.toast(message, "success")))


def refused(m: Explorer, action: str, error: Exception):
    return m, fx.toast(str(error.strerror if isinstance(error, OSError) and error.strerror else error), "error",
                    f"Could not {action}")


@update.key("n", help="new")
def ask_new(m: Explorer):
    folder = key_of(m.root, m.folder) if m.folder != m.root else "."
    return m, fx.prompt(f"New entry in {m.folder.name}/ (end with / for a folder)", title="New",
                     placeholder="name or folder/", on_submit=partial(create, folder=folder))


def create(m: Explorer, name: str, *, folder: str):
    try:
        path = files.create(m.root, m.root / folder, name)
    except (OSError, ValueError) as e:
        return refused(m, "create", e)
    return changed(m, key_of(m.root, path), f"{path.name} created")


@update.key("r", help="rename", when="marked")
def ask_rename(m: Explorer):
    if m.key is None:
        return m
    return m, fx.prompt(f"Rename {m.path.name} to", title="Rename", text=m.path.name,
                     on_submit=partial(renamed, key=m.key))


def renamed(m: Explorer, name: str, *, key: str):
    if name.strip() == Path(key).name:
        return m
    try:
        path = files.rename(m.root, m.root / key, name)
    except (OSError, ValueError) as e:
        return refused(m, "rename", e)
    return changed(m, key_of(m.root, path), f"renamed to {path.name}")


@update.key("d", help="delete", when="marked")
def ask_delete(m: Explorer):
    if m.key is None:
        return m
    path = m.path
    what = f"the folder {path.name} and everything in it" if is_folder(path) else path.name
    return m, fx.confirm(f"Delete {what}? This cannot be undone.", title="Delete", yes="Delete", danger=True,
                      on_yes=partial(deleted, key=m.key))


def deleted(m: Explorer, *, key: str):
    try:
        files.delete(m.root, m.root / key)
    except (OSError, ValueError) as e:
        return refused(m, "delete", e)
    return changed(m, None, f"{Path(key).name} deleted")
