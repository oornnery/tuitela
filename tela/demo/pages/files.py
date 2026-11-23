"""Arquivos: Tree com a pasta de verdade (montada sob demanda) e prévia com Code/Markdown."""

from __future__ import annotations

from pathlib import Path

from ... import (
    Click,
    Code,
    Key,
    Markdown,
    Model,
    Panel,
    Text,
    Tree,
    TreeNode,
    Update,
    Viewport,
    clamp,
    flatten_tree,
    row,
)
from ..page import Ctx, Page

ROOT = Path.cwd()
SKIP = {"__pycache__", "node_modules", ".venv", "dist", "build"}
MAX_ENTRIES = 200
MAX_PREVIEW = 30_000
LANGUAGES = {".py": "python", ".js": "javascript", ".ts": "javascript", ".rs": "rust", ".go": "go",
             ".sh": "bash", ".json": "json", ".toml": "toml"}


class State(Model):
    sel: int = 0
    open_dirs: frozenset = frozenset()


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
            return Text(f"pasta com {sum(1 for _ in path.iterdir())} itens", style="$muted")
        data = path.read_bytes()[:MAX_PREVIEW]
    except OSError as e:
        return Text(f"não deu para ler: {e}", style="$error")
    if b"\0" in data:
        return Text(f"arquivo binário ({path.stat().st_size} bytes)", style="$muted")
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
        Panel(Viewport(preview(node.data if node else None)), title=node.label if node else "prévia", grow=1),
        gap=1,
        grow=1,
    )


update = Update()


@update.key("up", "k", "down", "j", help="move")
def move(s: State, key: Key) -> State:
    step = -1 if key.name in ("up", "k") else 1
    return s.set(sel=clamp(s.sel + step, 0, len(rows_of(s)) - 1))


@update.key("enter", "right", "left", " ", help="abre/fecha pasta")
def toggle(s: State) -> State:
    rows = rows_of(s)
    node = rows[min(s.sel, len(rows) - 1)].node
    return s.set(open_dirs=s.open_dirs ^ {node.key}) if node.children else s


@update.on(Click, target=("files", int))
def click(s: State, msg: Click) -> State:
    clicked = s.set(sel=msg.target[1])
    return toggle(clicked) if msg.target[1] == s.sel else clicked


PAGE = Page("Arquivos", "Dados", "Tree com a pasta de verdade e prévia com Code/Markdown", view, '''
Tree(raizes, sel, expanded=pastas_abertas)     # filhos montados só quando a pasta abre
Code(texto, language="python", line_numbers=True)
''', State(), update)
