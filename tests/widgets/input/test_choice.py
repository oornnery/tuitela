"""Choices: RadioGroup, a List with checkboxes (`multi=True`) and the key/value editor."""

from tuitela import (
    Key,
    Release,
    render,
    render_to_string,
)
from tuitela.widgets.data.list import List, ListState
from tuitela.widgets.input.choice import RadioGroup
from tuitela.widgets.input.keyvalue import KeyValueEditor, KeyValueState


def keys(*names):
    return [Key(n) for n in names]


def test_radio_group_marks_selected_and_targets():
    buf = render(RadioGroup(["cash", "card"], 1, id="pay").pin(True), 20, 2)
    assert buf.lines() == ["( ) cash", "(●) card"]
    assert buf.target_at(1, 1) == ("pay", 1)


def test_list_state_chosen_follows_its_items():
    s = ListState(("a", "b", "c")).toggle(0).toggle(2)
    assert s.chosen == frozenset({0, 2}) and s.chosen_items == ("a", "c")
    assert s.remove("a").chosen_items == ("c",)
    assert s.with_items(("c", "x", "a")).chosen_items == ("c", "a")
    assert s.toggle(9) is s


def test_multi_list_draws_a_checkbox_per_item():
    s = ListState(("a", "b", "c"), index=2, chosen=frozenset({0}))
    lines = render_to_string(List(s, multi=True), 20, 3).split("\n")
    assert lines[0].endswith("[✓] a") and lines[1].endswith("[ ] b") and lines[2].startswith("›")


def test_key_value_state_editing():
    s = KeyValueState()
    assert len(s.rows) == 1 and s.col == 1
    for k in keys("H", "o", "s", "t", "tab", "x", "enter", "A", "tab", "1"):
        s = s.handle(k)
    assert s.pairs() == (("Host", "x"), ("A", "1"))
    s = s.set(col=0).handle(Key(" "))
    assert s.pairs() == (("Host", "x"),)  # a disabled row is left out
    s = s.handle(Key("ctrl+d"))
    assert len(s.rows) == 1 and s.row == 0
    assert (s.row, s.col) == (0, 0)
    assert (s.handle(Key("tab")).col, s.handle(Key("shift+tab")).col) == (1, 0)


def test_key_value_editor_renders_rows():
    s = KeyValueState().handle(Key("a")).handle(Key("tab")).handle(Key("b"))
    out = render_to_string(KeyValueEditor(s), 30, 3)
    assert "key" in out and "[✓]" in out and "a" in out and "b" in out


def test_choice_states_ignore_mouse_messages_instead_of_crashing():
    assert not ListState(("a",)).handles(Release(0, 0))
    assert not KeyValueState().handles(Release(0, 0))
