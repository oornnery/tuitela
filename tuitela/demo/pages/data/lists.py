"""Lists: ListView with a custom render and search; a Tree that opens and closes."""

from __future__ import annotations

from .... import (
    Click,
    Key,
    ListView,
    Model,
    Panel,
    Scroll,
    Selection,
    Text,
    Tree,
    TreeNode,
    Update,
    clamp,
    flatten_tree,
    row,
)
from ...page import Ctx, Page, Searched

FRUITS = (("Apple", "red", "$error"), ("Banana", "yellow", "$warning"), ("Grape", "purple", "$secondary"),
          ("Lime", "green", "$success"), ("Blueberry", "blue", "$primary"), ("Pear", "green", "$success"),
          ("Orange", "orange", "$warning"), ("Blackberry", "purple", "$secondary"), ("Kiwi", "green", "$success"))
FILES = (
    TreeNode("tuitela", (TreeNode("app.py"), TreeNode("style.py"), TreeNode("layout.py"),
                      TreeNode("demo", (TreeNode("app.py"), TreeNode("pages")))),),
    TreeNode("examples", (TreeNode("todo.py"), TreeNode("chat"), TreeNode("counter.py"))),
    TreeNode("README.md"),
)


class State(Model):
    fruit: Selection = Selection(count=len(FRUITS))
    tree: int = 0
    expanded: frozenset = frozenset({"tuitela"})
    on_list: bool = True


def found(ctx: Ctx) -> list:
    return [f for f in FRUITS if ctx.matches(f[0], f[1])]


def fruit_text(f) -> Text:
    return Text(("● ", f[2]), f[0], (f"  {f[1]}", "$muted"))


def view(s: State, ctx: Ctx):
    fruits = found(ctx)
    body = (ListView(fruits, min(s.fruit.index, len(fruits) - 1), render=fruit_text,
                     focused=ctx.focused and s.on_list, id="fruits")
            if fruits else Text("nothing found", style="$muted"))
    return row(
        Panel(body, title=f"ListView ({len(fruits)})", focused=ctx.focused and s.on_list, grow=1),
        Panel(Tree(FILES, s.tree, s.expanded, focused=ctx.focused and not s.on_list, id="tree"), title="Tree",
              focused=ctx.focused and not s.on_list, grow=1),
        gap=1,
        grow=1,
    )


update = Update()


@update.on(Searched)
def searched(s: State, msg: Searched) -> State:
    return s.set(fruit=s.fruit.resize(sum(msg.matches(f[0], f[1]) for f in FRUITS)))


@update.key("tab", help="list/tree")
def switch(s: State) -> State:
    return s.set(on_list=not s.on_list)


@update.on(Key, when=lambda s: s.on_list)
def list_keys(s: State, key: Key):
    return s.set(fruit=s.fruit.handle(key)) if s.fruit.handles(key) else None


@update.on(Key, when=lambda s: not s.on_list)
def tree_keys(s: State, key: Key):
    rows = flatten_tree(FILES, s.expanded)
    step = {"up": -1, "k": -1, "down": 1, "j": 1}.get(key.name)
    if step:
        return s.set(tree=clamp(s.tree + step, 0, len(rows) - 1))
    if key.name in ("enter", " ", "right", "left"):
        node = rows[s.tree].node
        return s.set(expanded=s.expanded ^ {node.id}) if node.children else s
    return None


@update.on(Click, target=("fruits", int))
def click_fruit(s: State, msg: Click) -> State:
    return s.set(on_list=True, fruit=s.fruit.to(msg.target[1]))


@update.on(Click, target=("tree", int))
def click_tree(s: State, msg: Click) -> State:
    i = msg.target[1]
    node = flatten_tree(FILES, s.expanded)[i].node
    s = s.set(on_list=False, tree=i)
    return s.set(expanded=s.expanded ^ {node.id}) if node.children else s


@update.on(Scroll, target=(lambda t: t in ("fruits", "tree"), int))
def wheel(s: State, msg: Scroll) -> State:
    """The wheel moves the selection of the list under the pointer (and focuses it)."""
    key = Key("down" if msg.delta > 0 else "up")
    on_list = msg.target[0] == "fruits"
    return (list_keys if on_list else tree_keys)(s.set(on_list=on_list), key)


PAGE = Page("Lists", "Data", "ListView with a custom render, search and Tree", view, '''
ListView(fruits, m.sel.index, render=lambda f: Text(f.name, style=f.color), id="list")
m.set(sel=m.sel.handle(key))              # Selection: ↑/↓ j/k home/end pgup/pgdn
Tree(roots, selected, expanded={"tuitela"})
''', State(), update, searchable=True)
