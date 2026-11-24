"""The explorer's screen: the tree on the left; on the right the path, a line of file info and the preview."""

from __future__ import annotations

from explorer.files import SORTS, human, info, is_folder
from explorer.preview import DRAWN, message
from explorer.state import Explorer
from explorer.update import clear_search, crumb, end_search, previewed, searched
from tuitela import Breadcrumbs, Col, Dock, Footer, Input, Node, Panel, Row, Text, Tree, Viewport

TREE_MIN, TREE_MAX = 24, 40  # columns of the tree panel, which takes a third of the width within them


def search_bar(m: Explorer) -> Node | None:
    if not (m.searching or m.query.value):
        return None
    note = " indexing…" if m.files is None else ""
    return Row(Text("/ ", style="$primary"),
               Input(m.query, placeholder="search names in every folder…", suffix=note, on_change=searched,
                     on_submit=end_search, on_cancel=clear_search, grow=1))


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
    parts = [(found.kind, "$primary"), ("  ", ""), (size, size_style), ("  ", ""), (found.mode, "$muted"),
             ("  ", ""), (found.modified, "$muted")]
    if found.target:
        parts += [("  → ", "$border"), (found.target, "$secondary")]
    if m.key in m.bookmarks:
        parts += [("  ★ bookmarked", "$warning")]
    return Text(*parts, wrap=False)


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


def view(m: Explorer) -> Node:
    path = m.path
    tree = Tree(m.tree, on_move=previewed, empty="nothing found", id="files")
    crumbs = Breadcrumbs((m.root.name, *path.relative_to(m.root).parts), on_pick=crumb)
    return Dock(Panel(Col(crumbs, info_line(m), shown(m), gap=1), title=path.name or m.root.name),
                left=Panel(Col(search_bar(m), tree), title=tree_title(m), width="33%", min_width=TREE_MIN,
                           max_width=TREE_MAX),
                bottom=Footer(), gap=1)
