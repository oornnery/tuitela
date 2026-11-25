"""Where the App finds widget states in the model, and default states owned by each instance."""

import pytest

from tuitela import App, Col, Field, Input, List, Model, Table, Update
from tuitela.core.wiring import index
from tuitela.testing import Tester


class Labelled(Model):
    row: tuple = ("label", Field())


class InDict(Model):
    fields: dict = None  # type: ignore[assignment]  # ty: ignore[invalid-assignment]


class InList(Model):
    fields: list = None  # type: ignore[assignment]  # ty: ignore[invalid-assignment]


def test_a_state_after_a_plain_value_in_a_tuple_keeps_its_edits():
    t = Tester(App(Labelled(), {}, lambda m: Col(Input(m.row[1]))))
    t.type("hello")
    assert t.model.row[1].value == "hello"


@pytest.mark.parametrize("model", [InDict(fields={"name": Field()}), InList(fields=[Field()])])
def test_a_state_in_a_dict_or_a_list_fails_loudly(model):
    with pytest.raises(TypeError, match="tuple"):
        index(model)


def test_a_dict_of_plain_values_is_fine():
    assert index(InDict(fields={"a": 1, "b": (2, 3)})) == {}


class Page(Model):
    inputs: tuple = (Field(), Field())


class Pages(Model):
    pages: tuple = (Page(), Page())


def test_a_tuple_default_holding_states_is_copied_per_instance():
    assert Pages().pages[0].inputs[0] is not Pages().pages[1].inputs[0]
    assert Page().inputs[0] is not Page().inputs[0]
    t = Tester(App(Pages(), {}, lambda m: Col(*(Input(f) for p in m.pages for f in p.inputs))))
    t.type("x")
    assert t.model.pages[0].inputs[0].value == "x" and t.model.pages[1].inputs[0].value == ""


class Extra(Model):
    extra: bool = False


def noop(m):
    return m


def lists_view(m: Extra):
    extra = [Table((("x", 1),), columns=("name", "n"), on_select=noop)] if m.extra else []
    return Col(*extra, Table((("r1", 1), ("r2", 2)), columns=("name", "n"), on_select=noop),
               List(("a", "b", "c", "d"), on_select=noop))


def test_a_widget_of_another_type_drawn_earlier_leaves_the_kept_state_and_the_focus_in_place():
    update = Update()
    update.key("e")(lambda m: m.set(extra=True))
    t = Tester(App(Extra(), update, lists_view))
    t.press("tab", "down", "down", "down")
    focus = t.focus
    t.press("e")
    assert t.focus == focus and "› d" in t.screen()
