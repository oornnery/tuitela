"""The explorer's screen: the tree on the left; on the right the path, a line of file info and the preview."""

from __future__ import annotations

from collections.abc import Callable

from explorer.files import SORTS, human, info, is_folder
from explorer.preview import DRAWN, message
from explorer.state import Explorer
from explorer.update import clear_search, crumb, end_search, previewed, searched
from tuitela import Breadcrumbs, Col, Dock, Footer, Help, Input, Panel, Row, Text, Tree, Viewport, Wrap
from tuitela.widget import Node

TREE_MIN, TREE_MAX = 24, 40  # columns of the tree panel, which takes a third of the width within them
FIRST_KEYS = (("/", "search"), ("ctrl+f", "find"))  # what fits of these is in the footer; ? lists every key
CHANGE_KEYS = (("n", "new"), ("r", "rename"), ("d", "delete"))
TREE_KEYS = (("+/-", "open/close all"), ("o", "sort"), (".", "hidden"), ("b", "bookmark"), ("c", "copy path"))
SEARCH_KEYS = (("enter", "keep the results"), ("esc", "clear"))
ALWAYS = (("?", "help"), ("q", "quit"))


def side(m: Explorer, on_pick: Callable | None = None):
    """The tree, under the search field while a search is open."""
    if m.searching or m.query.value:
        note = " indexing…" if m.files is None else ""
        with Row():
            yield Text("/ ", style="$primary")
            yield Input(m.query, placeholder="search names in every folder…", suffix=note, on_change=searched,
                        on_submit=end_search, on_cancel=clear_search, grow=1)
    yield Tree(m.tree, on_pick=on_pick, on_move=previewed, empty=empty_text(m), id="files")


def empty_text(m: Explorer) -> str:
    return "no file matches" if m.shown is not None else "empty: n adds a file"


def size_text(m: Explorer, kind: str, size: int) -> tuple[str, str]:
    if kind != "folder":
        return human(size), "bold"
    key = m.key or "."
    if m.sizing == key:
        return "measuring…", "$warning"
    measured = m.size_of(key)
    return (human(measured), "bold") if measured is not None else ("S measures", "$muted")


def info_line(m: Explorer) -> Node:
    found = info(m.path)
    if found is None:
        return Text("gone from the disk", style="$error")
    size, size_style = size_text(m, found.kind, found.size)
    parts = [Text((found.kind, "$primary"), "  ", (size, size_style), "  ", (found.mode, "$muted"), wrap=False),
             Text(found.modified, style="$muted", wrap=False)]
    if found.target:
        parts.append(Text(("→ ", "$border"), (found.target, "$secondary"), wrap=False))
    if m.key in m.bookmarks:
        parts.append(Text("★ bookmarked", style="$warning", wrap=False))
    return Wrap(*parts, gap=2)  # a narrow panel gives the date a line of its own


def tree_title(m: Explorer) -> str:
    flags = [f"by {SORTS[m.sort]}"] + (["hidden shown"] if m.hidden else [])
    return f"files · {' · '.join(flags)}"


def shown(m: Explorer) -> Node:
    """Images fill the panel as they are (a scrolled image cannot carry real pixels); the rest scrolls."""
    if m.preview is None or m.preview_stale:
        return message("loading…")
    node = m.preview
    if m.path.suffix.lower() in DRAWN and not is_folder(m.path):
        return Col(node, grow=1)
    return Viewport(node, key=("preview", str(m.path)), grow=1)  # a new file starts at the top


def footer(m: Explorer) -> Footer:
    if m.searching:
        return Footer(SEARCH_KEYS)
    marked = (("e", "edit"),) if m.on_file else (("S", "size"),) if m.on_folder else ()
    return Footer((*FIRST_KEYS, *marked, *CHANGE_KEYS, *TREE_KEYS), Help(ALWAYS, wrap=False))


def view(m: Explorer):
    yield body(m, bottom=footer(m))


def body(m: Explorer, on_pick: Callable | None = None, bottom: Node | None = None):
    """The tree and the marked entry; another app shows them in a part of its screen (the chat does)."""
    path = m.path
    left = Panel(side(m, on_pick), title=tree_title(m), width="33%", min_width=TREE_MIN, max_width=TREE_MAX)
    with Dock(left=left, bottom=bottom, gap=1, grow=1), Panel(title=path.name or m.root.name), Col(gap=1):
        yield Breadcrumbs((m.root.name, *path.relative_to(m.root).parts), on_pick=crumb)
        yield info_line(m)
        yield shown(m)
