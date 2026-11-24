"""File explorer: tree, breadcrumbs, search across folders, a fuzzy finder and a preview.

    uv run python examples/explorer.py [folder]

Shows: a Tree whose folders load on demand (`TreeNode(load=...)`), expand and collapse all, a search that
looks inside closed folders and opens the ones with matches, a fuzzy finder (ctrl+f) over every file built
in a background job (`work`), clickable Breadcrumbs, Code/Markdown in a scrolling Viewport and copying the path.
Every key in the footer is also a button.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from tuitela import (
    App,
    Breadcrumbs,
    Click,
    Code,
    Field,
    Footer,
    Input,
    Key,
    Markdown,
    Model,
    Panel,
    Picked,
    Scroll,
    Text,
    Tree,
    TreeNode,
    Update,
    Viewport,
    WorkDone,
    clamp,
    col,
    copy,
    flatten_tree,
    quit,
    row,
    toast,
    work,
)
from tuitela.widgets.finder import find

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
SKIP = {"__pycache__", "node_modules", ".venv", ".git", "dist", "build"}
MAX_ENTRIES = 300  # entries listed per folder
MAX_FILES = 50_000  # files the background scan indexes (search and finder)
MAX_MATCHES = 500  # search results shown in the tree
EXPAND_LIMIT = 200  # folders "expand all" opens, breadth first
MAX_PREVIEW = 40_000
PAGE = 10
WHEEL = 3
LANGUAGES = {".py": "python", ".js": "javascript", ".ts": "javascript", ".rs": "rust", ".go": "go",
             ".sh": "bash", ".json": "json", ".toml": "toml"}


class Explorer(Model):
    sel: int = 0
    open_dirs: frozenset = frozenset()
    scroll: int = 0
    searching: bool = False
    query: Field = Field()
    before: frozenset | None = None  # folders open before the search (restored when it is cleared)
    shown: frozenset | None = None  # under a search: the matching files and their folders
    files: tuple[str, ...] | None = None  # every file, from the background scan (None: not scanned yet)
    finder_wanted: bool = False  # ctrl+f arrived before the scan finished


# ---------------------------------------------------------------- the file system


def visible(path: Path) -> bool:
    return not path.name.startswith(".") and path.name not in SKIP


def listing(path: Path) -> list[Path]:
    try:
        entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError:
        return []
    return [e for e in entries if visible(e)][:MAX_ENTRIES]


def key_of(path: Path) -> str:
    return str(path.relative_to(ROOT))


def scan() -> tuple[str, ...]:
    """Every file under ROOT (relative paths), up to MAX_FILES. Runs in a background job."""
    found: list[str] = []
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP)
        base = Path(folder)
        found += [key_of(base / n) for n in sorted(names) if not n.startswith(".")]
        if len(found) >= MAX_FILES:
            break
    return tuple(found[:MAX_FILES])


def folders_of(key: str) -> set[str]:
    """The folders that hold `key` ("a/b/c.py" -> {"a", "a/b"})."""
    parts = Path(key).parts
    return {str(Path(*parts[:i])) for i in range(1, len(parts))}


# ---------------------------------------------------------------- the tree


def node(path: Path, shown: frozenset | None) -> TreeNode:
    if path.is_dir():
        return TreeNode(f"{path.name}/", key=key_of(path), data=path, load=lambda n: children(n.data, shown))
    return TreeNode(path.name, key=key_of(path), data=path)


def children(path: Path, shown: frozenset | None) -> tuple[TreeNode, ...]:
    return tuple(node(p, shown) for p in listing(path) if shown is None or key_of(p) in shown)


def rows_of(m: Explorer):
    return flatten_tree(children(ROOT, m.shown), m.open_dirs)


def current(m: Explorer) -> Path:
    rows = rows_of(m)
    return rows[min(m.sel, len(rows) - 1)].node.data if rows else ROOT


def preview(path: Path):
    try:
        if path.is_dir():
            return Text(f"folder with {sum(1 for _ in path.iterdir())} items", style="$muted")
        data = path.read_bytes()[:MAX_PREVIEW]
    except OSError as e:
        return Text(f"could not read it: {e}", style="$error")
    if b"\0" in data:
        return Text(f"binary file ({path.stat().st_size} bytes)", style="$muted")
    text = data.decode("utf-8", errors="replace")
    return Markdown(text) if path.suffix == ".md" else Code(text, LANGUAGES.get(path.suffix))


# ---------------------------------------------------------------- search


def searched(m: Explorer, query: Field) -> Explorer:
    """Filter by name inside every folder (once the scan is done) and open the folders with matches."""
    before = m.open_dirs if m.before is None else m.before
    text = query.value.lower()
    if not text:
        return m.set(query=query, open_dirs=before, before=None, shown=None, sel=0)
    if m.files is None:
        return m.set(query=query, before=before, sel=0)
    matches = [f for f in m.files if text in os.path.basename(f).lower()][:MAX_MATCHES]
    holders = set().union(*map(folders_of, matches)) if matches else set()
    return m.set(query=query, before=before, shown=frozenset(holders | set(matches)),
                 open_dirs=before | holders, sel=0)


def indexed(m: Explorer):
    """The model and the cmd that starts the scan, if it has not run yet."""
    return (m, work(scan, name="scan")) if m.files is None else m


update = Update()


@update.on(Key, when=lambda m: m.searching)
def search(m: Explorer, key: Key) -> Explorer:
    if key.name == "enter":
        return m.set(searching=False)
    if key.name == "esc":
        return searched(m, Field()).set(searching=False)
    return searched(m, m.query.handle(key))


@update.on(WorkDone, name="scan")
def scanned(m: Explorer, msg: WorkDone):
    ready = searched(m.set(files=msg.result, finder_wanted=False), m.query)
    return (ready, open_finder(ready)[1]) if m.finder_wanted else ready


# ---------------------------------------------------------------- keys


@update.key("up", "k", "down", "j", help="move")
def move(m: Explorer, key: Key) -> Explorer:
    step = -1 if key.name in ("up", "k") else 1
    return m.set(sel=clamp(m.sel + step, 0, len(rows_of(m)) - 1), scroll=0)


@update.key("enter", "right", "left", " ", help="open/close")
def toggle(m: Explorer) -> Explorer:
    rows = rows_of(m)
    if not rows:
        return m
    found = rows[min(m.sel, len(rows) - 1)].node
    return m.set(open_dirs=m.open_dirs ^ {found.key}) if found.expandable else m


@update.key("+", help="expand all")
def expand_all(m: Explorer) -> Explorer:
    """Open folders breadth first, up to EXPAND_LIMIT, so a huge tree cannot freeze the app."""
    opened, queue = set(m.open_dirs), [ROOT]
    while queue and len(opened) < EXPAND_LIMIT:
        folder = queue.pop(0)
        subfolders = [p for p in listing(folder) if p.is_dir()]
        opened |= {key_of(p) for p in subfolders[: EXPAND_LIMIT - len(opened)]}
        queue += subfolders
    return m.set(open_dirs=frozenset(opened))


@update.key("-", help="collapse all")
def collapse_all(m: Explorer) -> Explorer:
    return m.set(open_dirs=frozenset(), sel=0, scroll=0)


@update.key("pgdn", "pgup", help="scroll")
def page(m: Explorer, key: Key) -> Explorer:
    return m.set(scroll=max(0, m.scroll + (PAGE if key.name == "pgdn" else -PAGE)))


@update.key("/", help="search")
def start_search(m: Explorer):
    return indexed(m.set(searching=True))


@update.key("ctrl+f", help="find file")
def open_finder(m: Explorer):
    if m.files is None:
        return m.set(finder_wanted=True), [work(scan, name="scan"), toast("indexing files…", title="Finder")]
    return m, find(m.files, tag="find", title=f"Find in {ROOT.name}", preview=lambda key: preview(ROOT / key))


@update.on(Picked, tag="find")
def reveal(m: Explorer, msg: Picked) -> Explorer:
    """Open the folders that hold the picked file and select it."""
    shown = searched(m, Field()).set(searching=False)
    opened = shown.set(open_dirs=shown.open_dirs | folders_of(msg.value))
    rows = rows_of(opened)
    sel = next((i for i, r in enumerate(rows) if r.node.key == msg.value), 0)
    return opened.set(sel=sel, scroll=0)


@update.key("c", help="copy path")
def copy_path(m: Explorer):
    path = str(current(m))
    return m, [copy(path), toast(path, "success", "Path copied")]


update.key("q", help="quit")(quit)


# ---------------------------------------------------------------- mouse


@update.on(Click, target=("files", int))
def click(m: Explorer, msg: Click) -> Explorer:
    clicked = m.set(sel=msg.target[1], scroll=0)
    return toggle(clicked) if msg.target[1] == m.sel else clicked


@update.on(Click, target="search")
def click_search(m: Explorer):
    return start_search(m)


@update.on(Click, target=("crumbs", int))
def crumb(m: Explorer, msg: Click) -> Explorer:
    """Clicking a part of the path selects that folder."""
    parts = current(m).relative_to(ROOT).parts[: msg.target[1]]
    wanted = str(Path(*parts)) if parts else None
    for i, r in enumerate(rows_of(m)):
        if r.node.key == wanted:
            return m.set(sel=i, scroll=0)
    return m.set(sel=0, scroll=0)


@update.on(Scroll, target=("files", int))
def wheel_tree(m: Explorer, msg: Scroll) -> Explorer:
    return m.set(sel=clamp(m.sel + msg.delta, 0, len(rows_of(m)) - 1), scroll=0)


@update.on(Scroll)
def wheel_preview(m: Explorer, msg: Scroll) -> Explorer:
    return m.set(scroll=max(0, m.scroll + msg.delta * WHEEL))


# ---------------------------------------------------------------- view


def search_bar(m: Explorer):
    if not (m.searching or m.query.value):
        return None
    note = " indexing…" if m.files is None else ""
    return row(Text("/ ", style="$primary"), Input(m.query, placeholder="search names in every folder…",
                                                    focused=m.searching, suffix=note, grow=1), id="search")


def view(m: Explorer):
    rows = rows_of(m)
    sel = min(m.sel, len(rows) - 1)
    path = rows[sel].node.data if rows else ROOT
    crumbs = Breadcrumbs((ROOT.name, *path.relative_to(ROOT).parts), id="crumbs")
    tree = Tree(children(ROOT, m.shown), sel, m.open_dirs, id="files") if rows else \
        Text("nothing found", style="$muted")
    left = col(*(n for n in (search_bar(m), tree) if n is not None))
    return col(
        crumbs,
        row(Panel(left, title="files", focused=True, width=36),
            Panel(Viewport(preview(path), m.scroll), title=path.name, grow=1), gap=1, grow=1),
        Footer(update, model=m),
        gap=1,
    )


if __name__ == "__main__":
    App(Explorer(), update, view, theme_key="ctrl+t", border="square").run()
