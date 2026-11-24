"""Files: a Tree of the real folder (built on demand) and a preview with Code/Markdown."""

from __future__ import annotations

from pathlib import Path

from .... import (
    Click,
    Code,
    Key,
    Markdown,
    Model,
    Panel,
    Scroll,
    Text,
    Tree,
    TreeNode,
    Update,
    Viewport,
    clamp,
    flatten_tree,
    row,
)
from ...page import Ctx, Page

ROOT = Path.cwd()
SKIP = {"__pycache__", "node_modules", ".venv", "dist", "build"}
MAX_ENTRIES = 200
MAX_PREVIEW = 30_000
LANGUAGES = {".py": "python", ".js": "javascript", ".ts": "javascript", ".rs": "rust", ".go": "go",
             ".sh": "bash", ".json": "json", ".toml": "toml"}
WHEEL_LINES = 3
PAGE_LINES = 10


class State(Model):
    sel: int = 0
    open_dirs: frozenset = frozenset()
    scroll: int = 0  # first line of the preview


def dir_nodes(path: Path, open_dirs: frozenset) -> tuple[TreeNode, ...]:
    try:
        entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError:
        return ()
    out = []
    for e in entries[:MAX_ENTRIES]:
        if e.name.startswith(".") or e.name in SKIP:
            continue
        key = str(e.relative_to(ROOT))
        if e.is_dir():
            kids = dir_nodes(e, open_dirs) if key in open_dirs else (TreeNode("…", key=f"{key}/…"),)
            out.append(TreeNode(f"{e.name}/", kids, key=key, data=e))
        else:
            out.append(TreeNode(e.name, key=key, data=e))
    return tuple(out)


def rows_of(s: State):
    return flatten_tree(dir_nodes(ROOT, s.open_dirs), s.open_dirs)


def preview(path: Path | None):
    if path is None:
        return Text("")
    try:
        if path.is_dir():
            return Text(f"folder with {sum(1 for _ in path.iterdir())} items", style="$muted")
        data = path.read_bytes()[:MAX_PREVIEW]
    except OSError as e:
        return Text(f"could not read it: {e}", style="$error")
    if b"\0" in data:
        return Text(f"binary file ({path.stat().st_size} bytes)", style="$muted")
    text = data.decode("utf-8", errors="replace")
    return Markdown(text) if path.suffix == ".md" else Code(text, LANGUAGES.get(path.suffix), line_numbers=True)


def view(s: State, ctx: Ctx):
    roots = dir_nodes(ROOT, s.open_dirs)
    rows = flatten_tree(roots, s.open_dirs)
    sel = min(s.sel, len(rows) - 1)
    node = rows[sel].node if rows else None
    return row(
        Panel(Tree(roots, sel, s.open_dirs, focused=ctx.focused, id="files"), title=ROOT.name, focused=ctx.focused,
              width=34),
        Panel(Viewport(preview(node.data if node else None), s.scroll), title=node.label if node else "preview",
              id="preview", grow=1),
        gap=1,
        grow=1,
    )


update = Update()


def selected(s: State) -> Path | None:
    rows = rows_of(s)
    return rows[min(s.sel, len(rows) - 1)].node.data if rows else None


def preview_lines(s: State) -> int:
    path = selected(s)
    try:
        return path.read_bytes()[:MAX_PREVIEW].count(b"\n") if path is not None and path.is_file() else 0
    except OSError:
        return 0


def scroll_preview(s: State, delta: int) -> State:
    return s.set(scroll=clamp(s.scroll + delta, 0, preview_lines(s)))


@update.key("up", "k", "down", "j", help="move")
def move(s: State, key: Key) -> State:
    step = -1 if key.name in ("up", "k") else 1
    return s.set(sel=clamp(s.sel + step, 0, len(rows_of(s)) - 1), scroll=0)


@update.key("enter", "right", "left", " ", help="open/close folder")
def toggle(s: State) -> State:
    rows = rows_of(s)
    node = rows[min(s.sel, len(rows) - 1)].node
    return s.set(open_dirs=s.open_dirs ^ {node.key}) if node.children else s


@update.key("pgup", "pgdn", help="scroll preview")
def page_preview(s: State, key: Key) -> State:
    return scroll_preview(s, PAGE_LINES if key.name == "pgdn" else -PAGE_LINES)


@update.on(Click, target=("files", int))
def click(s: State, msg: Click) -> State:
    clicked = s.set(sel=msg.target[1], scroll=0 if msg.target[1] != s.sel else s.scroll)
    return toggle(clicked) if msg.target[1] == s.sel else clicked


@update.on(Scroll, target=("files", int))
def wheel_tree(s: State, msg: Scroll) -> State:
    return move(s, Key("down" if msg.delta > 0 else "up"))


@update.on(Scroll, target="preview")
def wheel_preview(s: State, msg: Scroll) -> State:
    return scroll_preview(s, msg.delta * WHEEL_LINES)


PAGE = Page("Files", "Data", "Tree of the real folder and a preview with Code/Markdown", view, '''
Tree(roots, sel, expanded=open_dirs)       # children built only when a folder opens
Code(text, language="python", line_numbers=True)
''', State(), update)
