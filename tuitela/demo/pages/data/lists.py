"""Lists: a List with a custom render, group headers, a separator, a sold-out item the mark skips and its own
filter (type to narrow it, esc clears); a Tree that opens and closes, with its guide lines in each style."""

from __future__ import annotations

from .... import List, Model, Panel, Row, Text, Tree, TreeNode, Update
from ....render.options import TreeGuides
from ....widgets.data.list import ListGroup
from ...page import Page, Searched

FRUITS = (ListGroup("Sweet"), ("Apple", "red", "$error"), ("Banana", "yellow", "$warning"),
          ("Grape", "purple", "$secondary"), ("Blueberry", "blue", "$primary"), ("Pear", "green", "$success"),
          ("Orange", "orange", "$warning"), ("Blackberry", "purple", "$secondary"), None, ListGroup("Sour"),
          ("Lime", "green", "$success"), ("Kiwi", "green", "$success"))
SOLD_OUT = ("Pear",)
GUIDES: tuple[TreeGuides, ...] = ("normal", "bold", "double", "ascii", "none")
FILES = (
    TreeNode("tuitela", (TreeNode("app.py"), TreeNode("style.py"), TreeNode("layout.py"),
                      TreeNode("demo", (TreeNode("app.py"), TreeNode("pages")))),),
    TreeNode("examples", (TreeNode("todo.py"), TreeNode("chat"), TreeNode("counter.py"))),
    TreeNode("README.md"),
)


class State(Model):
    chosen: str = "—"
    guides: TreeGuides = "normal"
    search: Searched = Searched("")  # the latest search text (/)


def found(s: State) -> list:
    """The fruits the search finds; the headers and the separator stay."""
    return [f for f in FRUITS if not isinstance(f, tuple) or s.search.matches(f[0], f[1])]


def fruit_text(f) -> Text:
    return Text(("● ", f[2]), f[0], (f"  {f[1]}", "$muted"))


def sold_out(f) -> bool:
    return f[0] in SOLD_OUT


def pick_fruit(s: State, fruit) -> State:
    return s.set(chosen=fruit[0])


def pick_file(s: State, node: TreeNode) -> State:
    return s.set(chosen=str(node.label))


update = Update()


@update.on(Searched)
def searched(s: State, msg: Searched) -> State:
    return s.set(search=msg)


@update.key("ctrl+g", help="next tree guides")
def next_guides(s: State) -> State:
    return s.set(guides=GUIDES[(GUIDES.index(s.guides) + 1) % len(GUIDES)])


def view(s: State):
    fruits = found(s)
    with Row(gap=1, grow=1):
        with Panel(title=f"List ({sum(isinstance(f, tuple) for f in fruits)})", grow=1):
            yield List(fruits, render=fruit_text, disabled=sold_out, filter=True, on_pick=pick_fruit,
                       empty="nothing found")
        with Panel(title=f"Tree · {s.guides}", grow=1):
            yield Tree(FILES, guides=s.guides, on_pick=pick_file, id="files")
            yield Text(f"chosen: {s.chosen} · ctrl+g: guides", style="$muted")


PAGE = Page("Lists", "Data", "List with a custom render, groups and a filter; Tree", view, '''
List(fruits, render=fruit_text, on_pick=pick)   # the App keeps mark and scroll
List((ListGroup("Sweet"), APPLE, None, PEAR), disabled=sold_out, filter=True)
Tree(roots, on_pick=pick_file, guides="bold")    # → ← open and close; enter picks
def pick(m, fruit): ...       # ↑/↓ home/end pgup/pgdn and the wheel: no code
''', State(), update, searchable=True)
