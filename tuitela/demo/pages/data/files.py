"""Files: a lazy Tree of the real folder (`file_roots`) and a preview with Code/Markdown."""

from __future__ import annotations

from pathlib import Path

from .... import Code, Markdown, Model, Panel, Row, Text, Tree, TreeNode, TreeState, Viewport, file_roots
from ...page import Page

ROOT = Path.cwd()
MAX_PREVIEW = 30_000
LANGUAGES = {".py": "python", ".js": "javascript", ".ts": "javascript", ".rs": "rust", ".go": "go",
             ".sh": "bash", ".json": "json", ".toml": "toml"}


class State(Model):
    tree: TreeState = TreeState(file_roots(ROOT))  # each folder lists its entries the first time it opens
    opened: str = ""


def picked(s: State, node: TreeNode) -> State:
    return s.set(opened=str(node.data.relative_to(ROOT)))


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


def view(s: State):
    node = s.tree.current
    path = node.data if node is not None else None
    title = f"{path.name} · enter opened {s.opened}" if path is not None and s.opened else (
        path.name if path is not None else "preview")
    with Row(gap=1, grow=1):
        with Panel(title=ROOT.name, width="35%"):
            yield Tree(s.tree, on_select=picked)
        with Panel(title=title, grow=1):
            yield Viewport(preview(path), focusable=True, key=title)


PAGE = Page("Files", "Data", "Lazy Tree of the real folder and a preview with Code/Markdown", view, '''
tree: TreeState = TreeState(file_roots(Path(".")))   # folders load when they open
Tree(m.tree, on_select=open_file)       # → ← open and close, enter on a file picks it
m.tree.current.data                     # the marked Path
Viewport(Code(text, language="python", line_numbers=True))   # scrolls by itself
''', State())
