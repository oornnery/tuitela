"""Explorador de arquivos: árvore, breadcrumbs e prévia com destaque de sintaxe.

    uv run python examples/explorer.py [pasta]

Mostra: Tree montada sob demanda, Breadcrumbs clicáveis, Code/Markdown na prévia, Viewport com
rolagem, busca por nome com `/` e cópia do caminho para a área de transferência.
"""

from __future__ import annotations

import sys
from pathlib import Path

from tela import (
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
    Scroll,
    Text,
    Tree,
    TreeNode,
    Update,
    Viewport,
    clamp,
    col,
    copy,
    flatten_tree,
    quit,
    row,
    toast,
)

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
SKIP = {"__pycache__", "node_modules", ".venv", ".git", "dist", "build"}
MAX_ENTRIES = 300
MAX_PREVIEW = 40_000
PAGE = 10
LANGUAGES = {".py": "python", ".js": "javascript", ".ts": "javascript", ".rs": "rust", ".go": "go",
             ".sh": "bash", ".json": "json", ".toml": "toml"}


class Explorer(Model):
    sel: int = 0
    open_dirs: frozenset = frozenset()
    scroll: int = 0
    searching: bool = False
    query: Field = Field()


def nodes(path: Path, m: Explorer) -> tuple[TreeNode, ...]:
    try:
        entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError:
        return ()
    query = m.query.value.lower()
    out = []
    for e in entries[:MAX_ENTRIES]:
        if e.name.startswith(".") or e.name in SKIP:
            continue
        key = str(e.relative_to(ROOT))
        if e.is_dir():
            kids = nodes(e, m) if key in m.open_dirs else (TreeNode("…", key=f"{key}/…"),)
            out.append(TreeNode(f"{e.name}/", kids, key=key, data=e))
        elif query in e.name.lower():
            out.append(TreeNode(e.name, key=key, data=e))
    return tuple(out)


def rows_of(m: Explorer):
    return flatten_tree(nodes(ROOT, m), m.open_dirs)


def current(m: Explorer) -> Path:
    rows = rows_of(m)
    return rows[min(m.sel, len(rows) - 1)].node.data if rows else ROOT


def preview(path: Path):
    try:
        if path.is_dir():
            return Text(f"pasta com {sum(1 for _ in path.iterdir())} itens", style="$muted")
        data = path.read_bytes()[:MAX_PREVIEW]
    except OSError as e:
        return Text(f"não deu para ler: {e}", style="$error")
    if b"\0" in data:
        return Text(f"arquivo binário ({path.stat().st_size} bytes)", style="$muted")
    text = data.decode("utf-8", errors="replace")
    return Markdown(text) if path.suffix == ".md" else Code(text, LANGUAGES.get(path.suffix))


update = Update()


@update.on(Key, when=lambda m: m.searching)
def search(m: Explorer, key: Key) -> Explorer:
    if key.name in ("enter", "esc"):
        return m.set(searching=False, query=m.query if key.name == "enter" else Field())
    return m.set(query=m.query.handle(key), sel=0)


@update.key("up", "k", "down", "j", help="move")
def move(m: Explorer, key: Key) -> Explorer:
    step = -1 if key.name in ("up", "k") else 1
    return m.set(sel=clamp(m.sel + step, 0, len(rows_of(m)) - 1), scroll=0)


@update.key("enter", "right", "left", " ", help="abre/fecha")
def toggle(m: Explorer) -> Explorer:
    rows = rows_of(m)
    if not rows:
        return m
    node = rows[min(m.sel, len(rows) - 1)].node
    return m.set(open_dirs=m.open_dirs ^ {node.key}) if node.children else m


@update.key("pgdn", "pgup", help="rola a prévia")
def page(m: Explorer, key: Key) -> Explorer:
    return m.set(scroll=max(0, m.scroll + (PAGE if key.name == "pgdn" else -PAGE)))


@update.key("/", help="busca")
def start_search(m: Explorer) -> Explorer:
    return m.set(searching=True)


@update.key("c", help="copia o caminho")
def copy_path(m: Explorer):
    path = str(current(m))
    return m, [copy(path), toast(path, "success", "Caminho copiado")]


update.key("q", help="sai")(quit)


@update.on(Click, target=("files", int))
def click(m: Explorer, msg: Click) -> Explorer:
    clicked = m.set(sel=msg.target[1], scroll=0)
    return toggle(clicked) if msg.target[1] == m.sel else clicked


@update.on(Click, target=("crumbs", int))
def crumb(m: Explorer, msg: Click) -> Explorer:
    """Clicar numa parte do caminho seleciona aquela pasta."""
    parts = current(m).relative_to(ROOT).parts[: msg.target[1]]
    wanted = str(Path(*parts)) if parts else None
    for i, r in enumerate(rows_of(m)):
        if r.node.key == wanted:
            return m.set(sel=i, scroll=0)
    return m.set(sel=0, scroll=0)


@update.on(Scroll)
def wheel(m: Explorer, msg: Scroll) -> Explorer:
    return m.set(scroll=max(0, m.scroll + msg.delta * 3))


def view(m: Explorer):
    roots = nodes(ROOT, m)
    rows = flatten_tree(roots, m.open_dirs)
    sel = min(m.sel, len(rows) - 1)
    path = rows[sel].node.data if rows else ROOT
    crumbs = Breadcrumbs((ROOT.name, *path.relative_to(ROOT).parts), id="crumbs")
    tree = Tree(roots, sel, m.open_dirs, id="files") if rows else Text("nada encontrado", style="$muted")
    search_bar = (row(Text("/ ", style="$primary"), Input(m.query, placeholder="filtrar por nome…",
                                                         focused=m.searching, grow=1))
                  if m.searching or m.query.value else None)
    left = col(*(n for n in (search_bar, tree) if n is not None))
    return col(
        crumbs,
        row(Panel(left, title="arquivos", focused=True, width=36),
            Panel(Viewport(preview(path), m.scroll), title=path.name, grow=1), gap=1, grow=1),
        Footer(update, model=m),
        gap=1,
    )


if __name__ == "__main__":
    App(Explorer(), update, view, theme_key="ctrl+t", border="square").run()
