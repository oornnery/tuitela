"""Drag and drop: Release in the parser, the Drag state, reorderable lists and tabs, SplitPane and dropped files."""

import os
from functools import partial

import pytest

from tuitela.core.app import App
from tuitela.core.drag import Drag, drag_ghost, dropped_paths, move, move_between
from tuitela.core.keys import Click, KeyParser, MouseMove, Paste, Release, Scroll
from tuitela.core.state import Model
from tuitela.core.update import Update
from tuitela.layout.box import Box
from tuitela.layout.overlay import Layers
from tuitela.layout.panes import SplitPane, SplitPaneState
from tuitela.render.node import Row, Text, render
from tuitela.render.style import DIM
from tuitela.testing import Tester
from tuitela.widgets.data.list import List, Rows
from tuitela.widgets.data.tabs import Tabs
from tuitela.widgets.dialogs.file import pick_file

# ---------------------------------------------------------------- parser


def test_parser_reports_release_and_keeps_other_mouse_events():
    events = KeyParser().feed(b"\x1b[<0;5;3M\x1b[<0;5;3m\x1b[<2;1;1m\x1b[<65;1;1M\x1b[<32;2;2M")
    assert events == [Click(4, 2), Release(4, 2), Release(0, 0, "right"), Scroll(0, 0, 1),
                      MouseMove(1, 1, "left")]


def test_parser_ignores_wheel_release_and_garbage():
    assert KeyParser().feed(b"\x1b[<64;1;1m\x1b[<1;;1m") == []


# ---------------------------------------------------------------- pure helpers


def test_move_to_puts_the_item_where_it_was_dropped():
    assert move(("a", "b", "c", "d"), 0, to=2) == (("b", "c", "a", "d"), 2)
    assert move(("a", "b", "c", "d"), 3, to=1) == (("a", "d", "b", "c"), 1)
    assert move(("a", "b"), 1, to=1) == (("a", "b"), 1)
    with pytest.raises(ValueError, match="out of a list"):
        move(("a",), 0, to=5)


def test_move_takes_by_or_to_but_not_both():
    assert move(("a", "b", "c"), 0, by=1) == (("b", "a", "c"), 1)
    for wrong in ({}, {"by": 1, "to": 2}):
        with pytest.raises(TypeError, match="by= or to="):
            move(("a", "b"), 0, **wrong)


def test_move_between_lists_and_to_the_end_of_an_empty_list():
    lists = {"todo": ("a", "b"), "done": ("x",)}
    assert move_between(lists, ("todo", 0), ("done", 0)) == {"todo": ("b",), "done": ("a", "x")}
    assert move_between(lists, ("todo", 1), "done") == {"todo": ("a",), "done": ("x", "b")}
    assert move_between(lists, ("todo", 0), ("todo", 1)) == {"todo": ("b", "a"), "done": ("x",)}
    assert lists == {"todo": ("a", "b"), "done": ("x",)}  # the original is unchanged
    with pytest.raises(ValueError):
        move_between(lists, ("nothing", 0), "done")


def test_drag_state_lifecycle():
    d = Drag(accepts=("todo",))
    assert not d.handles(Click(0, 0, target="other"))
    d = d.handle(Click(1, 1, target=("todo", 0)))
    assert d.source == ("todo", 0) and not d.active  # only pressed: not dragging yet
    d = d.handle(MouseMove(1, 2, "left", target=("todo", 1)))
    assert d.active and d.over == ("todo", 1) and (d.x, d.y) == (1, 2)
    d = d.handle(Release(1, 2, target=("todo", 1)))
    assert d.dropped == (("todo", 0), ("todo", 1)) and not d.active and d.source is None
    assert d.handle(MouseMove(0, 0, target=None)).dropped is None


def test_drag_without_motion_or_outside_targets_drops_nothing():
    d = Drag(accepts=("todo",))
    assert d.handle(Click(1, 1, target=("todo", 0))).handle(Release(1, 1, target=("todo", 0))).dropped is None
    moved = d.handle(Click(1, 1, target=("todo", 0))).handle(MouseMove(5, 5, "left", target="header"))
    assert moved.handle(Release(5, 5, target="header")).dropped is None


def test_motion_without_button_ends_drag_when_release_is_lost():
    d = Drag(accepts=("todo",)).handle(Click(1, 1, target=("todo", 0)))
    d = d.handle(MouseMove(1, 2, "left", target=("todo", 1)))
    d = d.handle(MouseMove(1, 2, None, target=("todo", 1)))
    assert d.dropped == (("todo", 0), ("todo", 1)) and d.source is None


# ---------------------------------------------------------------- full flow through the App


class Board(Model):
    todo: tuple = ("wash", "iron", "cook")
    done: tuple = ()
    drag: Drag = Drag(accepts=("todo", "done"))


board_update = Update()


@board_update.on((Click, MouseMove, Release))
def drag_cards(m, msg):
    if not m.drag.handles(msg):
        return None
    drag = m.drag.handle(msg)
    if drag.dropped is None:
        return m.set(drag=drag)
    return m.set(drag=drag, **move_between({"todo": m.todo, "done": m.done}, *drag.dropped))


def board_view(m):
    lists = Row(List(m.todo, drag=m.drag, id="todo", width=20, height=5),
                Box(List(m.done, drag=m.drag, id="done"), id="done", width=20, height=5))
    return Layers(lists, drag_ghost(m.drag, "moving"))


def point(t, target):
    for got, r in t.app._last.regions:
        if got == target:
            return r.x, r.y
    raise AssertionError(f"target is not on screen: {target!r}")


def test_kanban_drag_moves_card_between_lists():
    t = Tester(App(Board(), board_update, board_view), size=(60, 8))
    x, y = point(t, ("todo", 0))
    t.send(Click(x, y))
    t.send(MouseMove(x, y + 1, "left"))
    assert t.model.drag.over == ("todo", 1)
    assert "moving" in t.screen()
    t.send(MouseMove(30, 3, "left"))
    t.send(Release(30, 3))
    assert t.model.todo == ("iron", "cook") and t.model.done == ("wash",)
    assert "moving" not in t.screen()
    x, y = point(t, ("todo", 0))
    t.send(Click(x, y)).send(MouseMove(x, y + 1, "left")).send(Release(x, y + 1))
    assert t.model.todo == ("cook", "iron")


def test_rows_mark_the_dragged_row_and_the_drop_row():
    drag = Drag(accepts=("l",)).handle(Click(0, 0, target=("l", 0))).handle(MouseMove(0, 2, "left", target=("l", 2)))
    buf = render(Rows(["a", "b", "c"], -1, drag=drag, id="l"), 10, 3)
    assert buf.styles[2][2] & DIM  # dragged row: dimmed
    assert buf.chars[20] == "▶"  # insertion marker on the row under the pointer
    plain = render(Rows(["a", "b", "c"], -1, id="l"), 10, 3)
    assert plain.chars[20] != "▶"


def test_tabs_and_closable_tabs_show_drop_bar():
    drag = Drag(accepts=("t",)).handle(Click(0, 0, target=("t", 0))).handle(MouseMove(9, 0, "left", target=("t", 2)))
    for widget in (Tabs(["one", "two", "three"], drag=drag, id="t"),
                   Tabs(["one", "two", "three"], closable=True, drag=drag, id="t")):
        line = render(widget, 40, 2).lines()[0]
        assert "┃" in line
        assert line.rstrip().endswith("┃")  # past the last tab: dropping moves to the end


def test_tab_reorder_through_app():
    class Tabbed(Model):
        labels: tuple = ("a", "b", "c")
        drag: Drag = Drag(accepts=("tabs",))

    update = Update()

    @update.on((Click, MouseMove, Release))
    def drag_tab(m, msg):
        if not m.drag.handles(msg):
            return None
        drag = m.drag.handle(msg)
        if drag.dropped is None:
            return m.set(drag=drag)
        (_, i), (_, j) = drag.dropped
        return m.set(drag=drag, labels=move(m.labels, i, to=j)[0])

    t = Tester(App(Tabbed(), update, lambda m: Tabs(m.labels, drag=m.drag, id="tabs")), size=(30, 3))
    x0, y = point(t, ("tabs", 0))
    x2, _ = point(t, ("tabs", 2))
    t.send(Click(x0, y)).send(MouseMove(x2, y, "left")).send(Release(x2, y))
    assert t.model.labels == ("b", "c", "a")


class Scrolled(Model):
    labels: tuple = tuple(f"tab{i}" for i in range(10))
    drag: Drag = Drag(accepts=("tabs",))


def drag_scrolled(m: Scrolled, msg):
    if not m.drag.handles(msg):
        return None
    drag = m.drag.handle(msg)
    if drag.dropped is None:
        return m.set(drag=drag)
    (_, i), (_, j) = drag.dropped
    return m.set(drag=drag, labels=move(m.labels, i, to=j)[0])


def scrolled_view(m: Scrolled):
    return Tabs(m.labels, 8, drag=m.drag, id="tabs")  # 30 columns: the first tabs are scrolled out of sight


def test_a_drag_on_scrolled_tabs_moves_the_tabs_under_the_pointer():
    update = Update()
    update.on((Click, MouseMove, Release))(drag_scrolled)
    t = Tester(App(Scrolled(), update, scrolled_view), size=(30, 3))
    line = t.screen().splitlines()[0]
    assert line.startswith("‹") and "tab0" not in line
    source, target = line.index("tab6"), line.index("tab8")
    t.send(Click(source, 0)).send(MouseMove(target, 0, "left"))
    assert "┃" in t.screen().splitlines()[0]  # the drop bar, on the tab drawn there
    t.send(Release(target, 0))
    assert t.model.labels[6:9] == ("tab7", "tab8", "tab6")


def test_drag_ghost_follows_pointer_and_hides_when_idle():
    assert drag_ghost(Drag(), "x") is None
    drag = Drag(accepts=("l",)).handle(Click(0, 0, target=("l", 0))).handle(MouseMove(3, 1, "left", target=None))
    lines = render(Layers(Text(""), drag_ghost(drag, "card")), 20, 3).lines()
    assert "card" in lines[1] and lines[1].index("card") > 3


# ---------------------------------------------------------------- split pane


def test_split_pane_drag_ends_on_release():
    s = SplitPaneState().handle(Click(10, 1, target=("split", "divider")), "split")
    buf = render(SplitPane(Text("a"), Text("b"), s, id="split"), 21, 3)
    s = s.handle(MouseMove(15, 1, "left", target=buf.target_at(15, 1)), "split")
    assert s.dragging and s.handles(Release(16, 1), "split")
    s = s.handle(Release(16, 1, target=buf.target_at(16, 1)), "split")
    assert not s.dragging and s.ratio == pytest.approx(0.8)
    assert not s.handles(Click(0, 0, target=None), "split")  # another click no longer belongs to the divider


# ---------------------------------------------------------------- dropped files


@pytest.fixture
def files(tmp_path):
    (tmp_path / "façade copy.txt").write_text("x")
    (tmp_path / "b.txt").write_text("y")
    (tmp_path / "folder").mkdir()
    return tmp_path


def test_dropped_paths_parses_quoted_escaped_urls_and_several(files):
    spaced = files / "façade copy.txt"
    assert dropped_paths(f"'{spaced}'") == (spaced,)
    assert dropped_paths(f'"{spaced}"') == (spaced,)
    if os.name != "nt":  # on Windows the backslash separates folders: terminals there quote the path instead
        assert dropped_paths(str(spaced).replace(" ", "\\ ")) == (spaced,)
    assert spaced.as_uri().endswith("/fa%C3%A7ade%20copy.txt")  # file:///C:/... on Windows
    assert dropped_paths(spaced.as_uri()) == (spaced,)
    assert dropped_paths(f"'{spaced}' {files / 'b.txt'}\n") == (spaced, files / "b.txt")
    assert dropped_paths(f"{files / 'missing.txt'} some text") == ()
    assert dropped_paths("'no end \x00 \"") == ()


def run_dialog(dialog):
    got = []

    def picked(m, path):
        got.append(path)
        return m

    update = Update()
    update.on(Click)(lambda m: (m, dialog(on_pick=picked)))
    t = Tester(App(0, update, lambda m: Text("background", id="open")), size=(80, 24))
    t.click("open")
    return t, got


def test_pick_file_picks_a_dropped_file(files):
    t, got = run_dialog(partial(pick_file, files))
    t.send(Paste(f"'{files / 'façade copy.txt'}'"))
    assert got == [files / "façade copy.txt"] and t.dialog is None


def test_pick_file_navigates_to_a_dropped_folder_and_filters_plain_text(files):
    t, got = run_dialog(partial(pick_file, files.parent))
    t.send(Paste(str(files / "folder")))
    assert t.dialog.root == files / "folder" and got == []
    t.send(Paste("abc"))
    assert t.dialog.field.value == "abc"
