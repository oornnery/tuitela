"""Tags, Autocomplete, RadioGroup, List(multi=True), KeyValueEditor and Calendar wired by the App: keys, clicks and
callbacks with no app code."""

from datetime import date

from tuitela import App, Click, Col, Field, Footer, Input, Model, Scroll, Update
from tuitela.testing import Tester
from tuitela.widgets.data.list import List, ListState
from tuitela.widgets.input.autocomplete import Autocomplete, AutocompleteState
from tuitela.widgets.input.calendar import Calendar, CalendarState
from tuitela.widgets.input.choice import RadioGroup
from tuitela.widgets.input.keyvalue import KeyValueEditor, KeyValueState
from tuitela.widgets.input.tags import Tags, TagsState

CITIES = ("Lisbon", "London", "Lyon", "Paris")
SIZES = ("small", "medium", "large")
LANGS = ("python", "rust", "go")


class Shop(Model):
    note: Field = Field()
    tags: TagsState = TagsState(tags=("py",))
    city: AutocompleteState = AutocompleteState()
    size: str = "medium"
    langs: ListState = ListState(LANGS)
    headers: KeyValueState = KeyValueState()
    day: CalendarState = CalendarState(date(2024, 1, 31))
    log: tuple = ()


def logged(m: Shop, value) -> Shop:
    return m.set(log=(*m.log, value))


def set_size(m: Shop, size: str) -> Shop:
    return m.set(size=size)


def app(widget_view, size=(50, 14)) -> Tester:
    return Tester(App(Shop(), Update(), widget_view), size)


def click_text(t: Tester, text: str, skip: int = 0) -> Tester:
    """Click the first cell of `text` on screen (`skip` characters into it)."""
    for y, line in enumerate(t.screen().split("\n")):
        x = line.find(text)
        if x >= 0:
            return t.send(Click(x + skip, y))
    raise AssertionError(f"{text!r} is not on screen")


# ---------------------------------------------------------------- tags


def tags_view(m: Shop):
    return Col(Tags(m.tags, on_change=logged), Input(m.note), Footer())


def test_tags_add_remove_and_click_on_the_cross():
    t = app(tags_view)
    t.type("go").press("enter")
    assert t.model.tags.tags == ("py", "go") and t.model.log == (("py", "go"),)
    assert "add" in t.screen()  # the focused widget's keys in the footer
    t.press("backspace")
    assert t.model.tags.tags == ("py",)
    click_text(t, "py ×", skip=3)
    assert t.model.tags.tags == () and t.model.log[-1] == ()
    t.press("tab").type("x")
    assert t.model.note.value == "x" and t.model.tags.field.value == ""


# ---------------------------------------------------------------- autocomplete


def city_view(m: Shop):
    return Col(Autocomplete(m.city, CITIES, on_pick=logged), Input(m.note))


def test_autocomplete_keys_pick_with_tab_and_enter():
    t = app(city_view).type("L")
    assert "London" in t.screen() and "Lyon" in t.screen()
    t.press("down", "tab")
    assert t.model.city.value == "London" and t.model.log == ("London",) and t.focus == ("city",)
    t.press("tab")  # nothing shown now: tab moves the focus
    assert t.focus == ("note",)


def test_autocomplete_click_on_a_row_picks_and_outside_closes():
    t = app(city_view).type("Ly")
    click_text(t, "Lyon")
    assert t.model.city.value == "Lyon" and t.model.log == ("Lyon",)
    t.press("backspace")
    assert "Lyon" in t.screen()
    t.send(Click(30, 10))
    assert not t.model.city.open and t.focus == ("city",)  # the outside click only closed the dropdown
    t.press("esc")
    assert t.model.log == ("Lyon",)


# ---------------------------------------------------------------- choices


def choices_view(m: Shop):
    return Col(RadioGroup(SIZES, m.size, on_change=set_size),
               List(m.langs, multi=True, on_change=logged))


def test_radio_group_over_a_plain_value():
    t = app(choices_view)
    t.press("down")
    assert t.model.size == "large"
    t.press("home")
    assert t.model.size == "small"
    click_text(t, "medium")
    assert t.model.size == "medium"


def test_multi_list_toggles_by_key_and_click():
    t = app(choices_view).press("tab", " ", "down", " ")
    assert t.model.langs.chosen == frozenset({0, 1}) and t.model.log[-1] == ("python", "rust")
    click_text(t, "go")
    assert t.model.log[-1] == ("python", "rust", "go") and t.model.langs.index == 2
    t.press("n")
    assert t.model.log[-1] == ()


# ---------------------------------------------------------------- key-value


def headers_view(m: Shop):
    return Col(KeyValueEditor(m.headers, on_change=logged), Input(m.note))


def test_key_value_editor_edits_and_lets_tab_leave_at_the_last_cell():
    t = app(headers_view).type("Host").press("tab").type("x")
    assert t.model.headers.pairs() == (("Host", "x"),) and t.model.log[-1] == (("Host", "x"),)
    t.press("tab")  # the last cell: the focus leaves the editor
    assert t.focus == ("note",)
    t.press("shift+tab", "shift+tab")
    assert t.focus == ("headers",) and t.model.headers.col == 1


def test_key_value_editor_click_moves_to_a_cell_and_toggles_the_check():
    t = app(headers_view).type("Host")
    click_text(t, "[✓]")
    assert not t.model.headers.current.enabled and t.model.log[-1] == ()


# ---------------------------------------------------------------- calendar


def calendar_view(m: Shop):
    return Col(Calendar(m.day, on_pick=logged), Input(m.note))


def test_calendar_moves_by_key_and_picks_with_enter_and_click():
    t = app(calendar_view)
    t.press("right")
    assert t.model.day.value == date(2024, 2, 1) and t.model.log == ()
    t.press("enter")
    assert t.model.log == (date(2024, 2, 1),)
    click_text(t, " 15", skip=1)
    assert t.model.day.value == date(2024, 2, 15) and t.model.log[-1] == date(2024, 2, 15)
    click_text(t, "›")
    assert t.model.day.value == date(2024, 3, 15) and len(t.model.log) == 2


def test_multi_list_wheel_moves_the_mark():
    t = app(choices_view)
    t.send(Scroll(4, 4, 2))
    assert t.model.langs.index == 2 and t.model.log == ()
