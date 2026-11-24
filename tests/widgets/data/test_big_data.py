"""Big data in Tree, List, Table and Log: work kept between frames gives the same result as measuring again."""

from tuitela import App, Model, Text, render_to_string, row
from tuitela.render.text import str_width
from tuitela.testing import Tester
from tuitela.widgets.data.json import json_tree
from tuitela.widgets.data.list import List, ListState, Rows
from tuitela.widgets.data.log import Log, LogState
from tuitela.widgets.data.table import Table
from tuitela.widgets.data.tree import Tree, TreeNode, TreeState

LOADS: list = []
BIG = 5000


def listed(node: TreeNode) -> tuple[TreeNode, ...]:
    LOADS.append(node.id)
    return tuple(TreeNode(f"file {i}") for i in range(BIG))


def old_rows(state: TreeState) -> list[Text]:
    """The rows as the tree built them before it built only the drawn ones."""
    out = []
    for r in state.rows:
        n = r.node
        icon = ("▾ " if n.id in state.expanded else "▸ ") if n.expandable else "  "
        out.append(Text((r.prefix, "$border"), (icon, "$primary"), n.label, wrap=False))
    return out


LABELS = ("multi\nline label that is longer below", "a\ttab", Text(("styled", "bold"), " text"), "漢字 wide é",
          "long " * 20)


def test_moving_the_mark_keeps_the_rows_and_does_not_load_again():
    LOADS.clear()
    state = TreeState((TreeNode("big/", key="big", load=listed),), expanded=frozenset({"big"}))
    assert LOADS == ["big"]  # open but not loaded yet: flattening lists it
    moved = state.move(1).to(BIG).move(-3)
    assert moved.rows is state.rows and moved.index == BIG - 3 and LOADS == ["big"]
    closed = moved.toggle(state.rows[0].node)
    assert len(closed.rows) == 1 and closed.index == 0


def test_a_tree_measures_and_draws_like_one_text_per_row():
    roots = tuple(TreeNode(label, (TreeNode(label, key=(i, 1)),), key=i) for i, label in enumerate(LABELS))
    state = TreeState(roots, expanded=frozenset({0, 2, 4}))
    for width in (5, 12, 40, 200):
        old = Rows(old_rows(state), state.index, marker=" ")
        assert Tree(state).measure(width) == old.measure(width)
    data = TreeState(json_tree({"users": [{"name": "ana", "tags": ["a"] * 3}] * 4}), expanded=frozenset({"$.users"}))
    assert Tree(data).measure(80) == Rows(old_rows(data), 0, marker=" ").measure(80)
    assert render_to_string(row(Tree(state), Text("|")), 60, 12) == \
        render_to_string(row(Rows(old_rows(state), 0, marker=" ", focused=False), Text("|")), 60, 12)


def test_a_big_open_tree_moves_and_draws_the_marked_rows():
    class Big(Model):
        tree: TreeState = TreeState((TreeNode("big/", key="big", load=listed),), expanded=frozenset({"big"}))

    t = Tester(App(Big(), lambda m: Tree(m.tree)), (30, 5))
    t.press("end", "up")
    assert t.model.tree.index == BIG - 1 and t.model.tree.current.label == f"file {BIG - 2}"
    assert t.screen().split("\n")[-1].strip() == f"├─   file {BIG - 2}"  # the marked row


def test_list_width_follows_new_items_and_new_widths():
    items = tuple(f"item {i}" for i in range(100))
    assert Rows(items).measure(80) == (str_width("item 99") + 2, 100)
    assert Rows(items).measure(5) == (5, 100)
    longer = (*items, "a much longer item at the end")
    assert Rows(longer).measure(80)[0] == str_width(longer[-1]) + 2
    assert Rows(items, render=lambda s: s.upper() + "!").measure(80)[0] == str_width("ITEM 99!") + 2


def test_a_list_of_many_items_moves_with_the_keys():
    class Many(Model):
        items: ListState = ListState(tuple(f"item {i}" for i in range(BIG)))

    t = Tester(App(Many(), lambda m: row(List(m.items), Text("|"))), (30, 4))
    t.press("end", "up")
    assert t.model.items.index == BIG - 2 and "item 4998" in t.screen()
    assert t.screen().split("\n")[0].index("|") == len(f"› item {BIG - 1}")


def test_table_widths_of_ragged_rows_numbers_and_no_rows():
    rows = (("1", "a"), ("22", "bbb", "extra"), ("333",), (4444, None))
    table = Table(rows, columns=("n", "name"))
    assert table._widths() == [4, 4]  # "name" is the widest in its column; a row with a third cell is cut
    assert Table((), columns=("one", "three"))._widths() == [3, 5]
    assert Table((("├ é漢",),), columns=("x",))._widths() == [str_width("├ é漢")]


def test_a_filtered_log_shows_new_lines_of_its_levels():
    class Logs(Model):
        log: LogState = LogState()

    m = Logs(log=LogState().write("a").write("bad", level="error"))
    view = lambda m: Log(m.log, levels={"error"})  # noqa: E731
    t = Tester(App(m, view), (20, 3))
    assert "bad" in t.screen() and "a\n" not in t.screen()
    t.app.model = t.model.set(log=t.model.log.write("worse", level="error"))
    t.press("f12")
    assert "worse" in t.screen()
