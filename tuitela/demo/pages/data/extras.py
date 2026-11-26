"""Data extras: the mark and the selected look of a List and of a Table, a Tree that tells what opened and where the
mark went, both emptied with a key to show their `empty=` text, Tabs and a Menu that are only drawn, and a Finder with
its preview below the list."""

from __future__ import annotations

from .... import (
    Col,
    List,
    ListState,
    Menu,
    Model,
    Panel,
    Row,
    Table,
    TableState,
    Tabs,
    Text,
    Tree,
    TreeNode,
    Update,
    remove_at,
)
from ....widgets.data.finder import Finder, FinderState
from ...page import Page

FRUITS = ("apple", "banana", "grape")
COLUMNS = ("name", "kind")
FOODS = (("apple", "fruit"), ("carrot", "root"), ("rice", "grain"))
FILES = (TreeNode("src", (TreeNode("app.py"), TreeNode("view.py"))), TreeNode("docs", (TreeNode("guide.md"),)),
         TreeNode("README.md"))
ACTIONS = ("New", ("Save", "ctrl+s"), None, "Close")
COMMANDS = ("build", "test", "lint", "format", "publish", "clean")
SELECTED = "bold $bg on $warning"  # the marked row, instead of the theme's primary
COLUMN_GAP = 4
TREE_ROWS = 5
FINDER_ROWS = 6


class State(Model):
    picks: ListState = ListState(FRUITS, chosen=frozenset({1}))
    table: TableState = TableState(COLUMNS, FOODS)
    cmds: FinderState = FinderState(COMMANDS)
    last: str = "nothing yet"
    filled: bool = True  # e empties the Table and the Tree: they show their `empty=` text
    tabs: tuple[str, ...] = ("One", "Two", "Three")
    tab: int = 1


def switched(s: State, tab: int) -> State:
    return s.set(tab=tab, last=f"Tabs on_change: {s.tabs[tab]}")


def closed(s: State, tab: int) -> State:
    tabs = remove_at(s.tabs, tab) or ("One", "Two", "Three")  # the last one closed: they come back
    return s.set(tabs=tabs, tab=min(s.tab, len(tabs) - 1), last=f"Tabs on_close: {s.tabs[tab]}")


def acted(s: State, label: str) -> State:
    return s.set(last=f"Menu on_pick: {label}")


def chosen(s: State, items: tuple[str, ...]) -> State:
    return s.set(last=f"List on_change: {', '.join(items) or 'none'}")


def opened(s: State, node: TreeNode) -> State:
    return s.set(last=f"Tree on_toggle: {node.label}")


def marked(s: State, node: TreeNode) -> State:
    return s.set(last=f"Tree on_move: {node.label}")


def ran(s: State, command: str) -> State:
    return s.set(last=f"Finder on_pick: {command}")


def about(command: str) -> Text:
    return Text(f"runs: {command}", style="$muted")


def rows(s: State):
    with Row(gap=1):
        with Panel(title="List", subtitle="marker=, selected_style=", grow=1):
            yield List(s.picks, multi=True, marker="▸", selected_style=SELECTED, on_change=chosen)
        title = f"Table · {len(s.table)} rows"
        with Panel(title=title, subtitle="header_style=, gap=4, empty=  (e empties)", grow=1):
            yield Table(s.table, header_style="bold $secondary", selected_style=SELECTED, gap=COLUMN_GAP,
                        empty="no rows yet")


def trees(s: State):
    with Row(gap=1, height=TREE_ROWS):
        with Panel(title="Tree", subtitle="on_toggle=, on_move=, empty=  (e empties)", grow=1):
            yield Tree(FILES if s.filled else (), on_toggle=opened, on_move=marked, empty="no files", key="tree")
        with Panel(title="Tabs and a Menu bar", subtitle="closable=, horizontal=", grow=1):
            yield Tabs(s.tabs, s.tab, closable=True, on_change=switched, on_close=closed, id="tabs")
            yield Menu(ACTIONS, horizontal=True, on_pick=acted, id="bar")


def view(s: State):
    with Col(gap=1):
        yield from rows(s)
        yield from trees(s)
        with Panel(title="Finder(side=False, placeholder=, title=)", subtitle=f"last event · {s.last}"):
            yield Finder(s.cmds, preview=about, side=False, placeholder="command…", title="about", on_pick=ran,
                         height=FINDER_ROWS)


update = Update()


@update.key("e", help="empty or fill the Table and the Tree")
def toggle_rows(s: State) -> State:
    filled = not s.filled
    return s.set(filled=filled, table=s.table.with_rows(FOODS if filled else ()))


PAGE = Page("Data extras", "Data", "marks and looks of List and Table, empty Table and Tree, Tree events, a Finder "
            "with its preview below", view, '''
List(m.picks, multi=True, marker="▸", selected_style=SELECTED, on_change=chosen)
Table(m.rows, header_style="bold $secondary", selected_style=SELECTED, gap=4)
Table(m.rows, empty="no rows yet")       Tree(roots, empty="no files")     # no rows
Tree(roots, on_toggle=opened, on_move=marked)    # opened(m, node)    marked(m, node)
Tabs(m.tabs, m.tab, closable=True, on_close=closed)    Menu(items, horizontal=True)
Finder(m.cmds, preview=about, side=False, placeholder="command…", title="about")
''', State(), update)
