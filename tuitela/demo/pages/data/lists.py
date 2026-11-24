"""Lists: List with a custom render and search; a Tree that opens and closes."""

from __future__ import annotations

from .... import List, Model, Panel, Text, Tree, TreeNode, Update, row
from ...page import Page, Searched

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
    chosen: str = "—"
    search: Searched = Searched("")  # the latest search text (/)


def found(s: State) -> list:
    return [f for f in FRUITS if s.search.matches(f[0], f[1])]


def fruit_text(f) -> Text:
    return Text(("● ", f[2]), f[0], (f"  {f[1]}", "$muted"))


def pick_fruit(s: State, fruit) -> State:
    return s.set(chosen=fruit[0])


def pick_file(s: State, node: TreeNode) -> State:
    return s.set(chosen=str(node.label))


update = Update()


@update.on(Searched)
def searched(s: State, msg: Searched) -> State:
    return s.set(search=msg)


def view(s: State):
    fruits = found(s)
    return row(
        Panel(List(fruits, render=fruit_text, on_select=pick_fruit, empty="nothing found"),
              title=f"List ({len(fruits)})", grow=1),
        Panel(Tree(FILES, on_select=pick_file), Text(f"chosen: {s.chosen}", style="$muted"), title="Tree", grow=1),
        gap=1,
        grow=1,
    )


PAGE = Page("Lists", "Data", "List with a custom render, search and Tree", view, '''
List(fruits, render=fruit_text, on_select=pick)   # the App keeps mark and scroll
Tree(roots, on_select=pick_file)    # → ← open and close; enter on a leaf picks it
def pick(m, fruit): ...       # ↑/↓ j/k home/end pgup/pgdn and the wheel: no code
''', State(), update, searchable=True)
