"""The pipeline example: boxes, wires and numbers, and the way back from each change."""

import itertools

import pipeline as p
import pytest

from tuitela import App
from tuitela.graphics.nodes import Wire, box_rect
from tuitela.testing import Tester


@pytest.fixture
def running() -> Tester:
    return Tester(App(p.starter(), p.update, p.view), (80, 24))


def body(t: Tester, box_id: str) -> str:
    return t.model.editor.box(box_id).body[0]


def test_the_starting_graph_fits_in_80_columns(running):
    t = running
    screen = t.screen()
    assert body(t, "result4") == "= -7" and body(t, "result7") == "= 14"
    assert screen.count("Result") == 2 and "8 boxes · 7 wires" in screen
    last = screen.rstrip().splitlines()[-1]
    assert "u undo" in last and last.endswith("? help · q quit")


def test_changes_are_told_with_the_titles_of_the_boxes(running):
    t = running
    t.press("tab", "tab", "tab", "delete")
    assert "removed Add" in t.screen() and "7 boxes · 3 wires" in t.screen()
    wire = Wire("number0", "out", "neg3", "x")
    m = t.model.set(editor=t.model.editor.connect(wire))
    assert p.changed(m, m.editor.change).status == "connected Number → Negate (x)"
    loop = m.editor.connect(Wire("neg3", "out", "neg3", "x")).change
    assert p.changed(m, loop).status == "Negate → Negate (x) would make a loop"


def test_a_box_says_which_inputs_it_needs(running):
    t = running
    t.press("a")
    added = t.model.editor.selected
    assert body(t, added) == "needs a, b"
    t.press("esc", "tab", "c", *["tab"] * 5, "enter")  # number0 to the next box with inputs, up to the new one
    assert body(t, added) == "needs b" and "needs b" in t.screen(), t.screen()


def test_new_boxes_land_on_free_cells_in_view(running):
    t = running
    t.press("n", "a", "m", "x", "r", "n")
    rects = [box_rect(b) for b in t.model.editor.boxes]
    for one, other in itertools.combinations(rects, 2):
        both = one.intersect(other)
        assert both.w <= 0 or both.h <= 0
    new, (left, top), (w, h) = rects[-1], t.model.editor.scroll, t.model.editor.drawn.size
    assert left <= new.x and new.x + new.w <= left + w and top <= new.y and new.y + new.h <= top + h


def test_undo_takes_back_a_removal_a_number_and_an_added_box(running):
    t = running
    start = t.model.graph
    t.press("tab", "+", "+")
    assert body(t, "result4") == "= -9" and "Number is now 5" in t.screen()
    t.press("tab", "tab", "delete", "n")
    assert "9" not in body(t, "result4")
    t.press("u", "u")
    assert body(t, "result4") == "= -9" and len(t.model.editor.wires) == 7
    t.press("u", "u")
    assert t.model.graph == start
    t.press("u")
    assert "nothing to undo" in t.screen()


def test_undo_keeps_the_place_a_box_was_moved_to(running):
    t = running
    t.press("tab", "down", "down")
    moved = t.model.editor.box("number0").at
    t.press("+", "u")
    assert t.model.editor.box("number0").at == moved and t.model.numbers[0] == ("number0", 3)
    t.press("n", "esc", "tab", "right", "n")
    moved = t.model.editor.box("number0").at
    t.press("u", "u")
    assert t.model.editor.box("number0").at == moved


def test_undo_skips_an_arrangement_a_move_replaced(running):
    t = running
    t.press("tab", "+", "down", "o", "down", "u")
    assert t.model.numbers[0] == ("number0", 3)


def test_plus_without_a_number_says_what_to_do(running):
    t = running
    t.press("+")
    assert "select a Number box first (tab)" in t.screen()


def test_the_footer_follows_the_wire_being_made(running):
    t = running
    t.press("tab", "c")
    assert "enter connect" in t.screen() and "u undo" not in t.screen()


def test_an_empty_canvas_says_how_to_start(running):
    t = Tester(App(p.Pipeline(), p.update, p.view), (60, 20))
    assert "0 boxes · 0 wires" in t.screen() and "n number · a add · m multiply" in t.screen()
    t.press("n")
    assert "1 box · 0 wires" in t.screen()
