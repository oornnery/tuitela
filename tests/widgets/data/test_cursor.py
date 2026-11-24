"""The list keys behave the same in every list-like state (`row_step`); Tree's `on_move`; `empty=` on Table/Tree."""

import pytest

from tuitela import App, Key, Model, Scroll, Update, render_to_string
from tuitela.core.keys import row_step
from tuitela.testing import Tester
from tuitela.widgets.data.list import ListState
from tuitela.widgets.data.table import Table, TableState
from tuitela.widgets.data.tree import Tree, TreeNode, TreeState
from tuitela.widgets.input.choice import RadioGroup
from tuitela.widgets.input.select import SelectState

ITEMS = tuple(f"item {i}" for i in range(30))
MOVES = [(Key("down"), 6), (Key("j"), 6), (Key("up"), 4), (Key("pgdn"), 15), (Key("pgup"), 0), (Key("home"), 0),
         (Key("end"), 29), (Scroll(0, 0, 2), 7)]


def test_row_step_clamps_and_ignores_other_messages():
    assert row_step(Key("pgdn"), 25, 30) == 29 and row_step(Key("pgup"), 3, 30) == 0
    assert row_step(Key("x"), 3, 30) is None and row_step(Key("enter"), 3, 30) is None
    assert row_step(Key("end"), 0, 0) == 0  # an empty list stays at 0


@pytest.mark.parametrize(("msg", "index"), MOVES)
def test_list_table_tree_and_select_move_alike(msg, index):
    nodes = tuple(TreeNode(i) for i in ITEMS)
    states = [ListState(ITEMS, 5), TableState(("name",), tuple((i,) for i in ITEMS), index=5), TreeState(nodes, 5)]
    for state in states:
        assert state.handles(msg) and state.handle(msg).index == index, type(state).__name__
    if isinstance(msg, Key):  # an open dropdown takes keys only
        assert SelectState(ITEMS, open=True, highlighted=5).handle(msg).highlighted == index


def chose(m: Model, option: str) -> Model:
    return m


def test_radio_group_takes_pgdn_and_end_and_scrolls_to_the_choice():
    radio = RadioGroup(ITEMS, 5, on_change=chose)
    assert radio.react(Key("pgdn"))[1] == (("change", "item 15"),)
    assert radio.react(Key("end"))[1] == (("change", "item 29"),)
    assert not radio.handles(Scroll(0, 0, 1))  # the wheel scrolls what is around it
    assert "item 29" in render_to_string(RadioGroup(ITEMS, 29), 20, 3)


class Files(Model):
    tree: TreeState = TreeState((TreeNode("a"), TreeNode("b"), TreeNode("c")))
    marked: tuple = ()


def marked(m: Files, node: TreeNode) -> Files:
    return m.set(marked=(*m.marked, node.label))


def files_view(m: Files):
    return Tree(m.tree, on_move=marked, id="t")


def test_tree_on_move_runs_each_time_the_mark_moves():
    t = Tester(App(Files(), Update(), files_view), (20, 4))
    t.press("down", "down", "down")  # the last press does not move: no call
    assert t.model.marked == ("b", "c")
    t.click(("t", 0))
    assert t.model.marked == ("b", "c", "a")
    t.send(Scroll(0, 0, 1))
    assert t.model.marked[-1] == "b"


def test_empty_table_and_tree_show_the_empty_text():
    table = render_to_string(Table(TableState(("name", "size")), empty="no files"), 20, 4)
    assert table.split("\n")[0].startswith("name") and "no files" in table
    assert render_to_string(Tree((), empty="nothing here"), 20, 2) == "nothing here"
