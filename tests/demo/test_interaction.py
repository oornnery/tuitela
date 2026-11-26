"""Every demo page's code sample fits, and the states behind the pages take clicks and keys."""

from __future__ import annotations

import pytest

from tuitela import Autocomplete, AutocompleteState, Click, Key, KeyValueEditor, KeyValueState, SelectState, demo


@pytest.mark.parametrize("name", [p.name for p in demo.PAGES])
def test_code_sample_fits_the_code_box(name: str):
    page = next(p for p in demo.PAGES if p.name == name)
    assert all(len(line) <= 86 for line in page.code.strip("\n").splitlines())  # cut at 120 columns otherwise


# ---------------------------------------------------------------- the states behind the pages


def test_suggest_click_on_a_row_picks_and_anywhere_else_closes():
    items = ("Accept", "Accept-Charset", "Accept-Encoding")
    typed = Autocomplete(AutocompleteState().handle(Key("A"), items), items, id="h")
    assert typed.handles(Click(0, 0, target=None))
    assert not typed.react(Click(0, 0, target="elsewhere"))[0].open
    assert typed.react(Click(0, 0, target=("h", 1)))[0].value == "Accept-Charset"
    assert not Autocomplete(AutocompleteState(), items, id="h").handles(Click(0, 0, target="elsewhere"))  # nothing open


def test_select_state_tab_closes_the_open_dropdown():
    opened = SelectState(options=("a", "b")).handle(Key("enter"))
    assert opened.handles(Key("tab")) and not opened.handle(Key("tab")).open
    assert not SelectState(options=("a", "b")).handles(Key("tab"))  # closed: tab belongs to the app


def test_key_value_state_click_moves_to_the_cell_and_toggles_the_check():
    kv = KeyValueEditor(KeyValueState(), id="kv")
    assert kv.react(Click(0, 0, target=("kv", 0, 2)))[0].col == 2
    assert not kv.react(Click(0, 0, target=("kv", 0, 0)))[0].current.enabled
    assert not kv.handles(Click(0, 0, target=("kv", 5, 0))) and not kv.handles(Click(0, 0))
