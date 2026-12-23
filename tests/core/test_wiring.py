"""Wiring: states found in the model, focus kept by the App, routing, callbacks, effects and screens."""

import asyncio
import gc
import sys

import pytest

from tuitela import (
    App,
    Button,
    Checkbox,
    Click,
    Col,
    Field,
    Footer,
    Input,
    Key,
    List,
    ListState,
    Model,
    Panel,
    Row,
    Scroll,
    Select,
    SelectState,
    Slider,
    Spinner,
    Switch,
    Text,
    TextArea,
    Update,
    Viewport,
    fx,
)
from tuitela.core import wiring
from tuitela.core.keys import Press
from tuitela.core.wiring import get_path, index, set_path
from tuitela.render.node import render
from tuitela.testing import Tester
from tuitela.widgets.dialogs.color import pick_color
from tuitela.widgets.dialogs.date import pick_date
from tuitela.widgets.dialogs.settings import Setting

# ---------------------------------------------------------------- models and views used below


class Form(Model):
    name: Field = Field()
    email: Field = Field()


class Page(Model):
    form: Form = Form()
    rows: tuple = ()


class Line(Model):
    note: Field = Field()


class Notes(Model):
    rows: tuple[Line, ...] = (Line(Field("a")), Line(Field("b")))


class Two(Model):
    first: Field = Field()
    second: Field = Field()
    swapped: bool = False
    log: tuple = ()
    agree: bool = False
    dark: bool = False
    volume: float = 50
    items: ListState = ListState(("x", "y", "z"))
    mode: SelectState = SelectState(options=("auto", "manual", "off"))


def logged(m: Two, *entry) -> Two:
    return m.set(log=(*m.log, entry))


def two_view(m: Two):
    fields = (Input(m.second), Input(m.first)) if m.swapped else (Input(m.first), Input(m.second))
    return Col(*fields)


def app(model, view, update=None, size=(40, 12)) -> Tester:
    return Tester(App(model, update or Update(), view), size)


# ---------------------------------------------------------------- identity lookup and write-back


def test_index_finds_states_at_the_top_in_nested_models_and_in_tuples_of_models():
    page = Page(rows=(Line(Field("x")), Line(Field("y"))))
    paths = index(page)
    assert paths[id(page.form.name)] == ("form", "name")
    assert paths[id(page.rows[1].note)] == ("rows", 1, "note")
    assert get_path(page, ("rows", 1, "note")).value == "y"
    moved = set_path(page, ("rows", 1, "note"), Field("z"))
    assert moved.rows[1].note.value == "z" and moved.rows[0] is page.rows[0] and page.rows[1].note.value == "y"


def test_index_skips_tuples_of_plain_values():
    class Big(Model):
        numbers: tuple = tuple(range(10_000))
        name: Field = Field()

    big = Big()
    assert index(big) == {id(big.name): ("name",)}


def test_the_same_state_object_in_two_fields_is_a_clear_error():
    shared = Field()
    with pytest.raises(ValueError, match="the same Field is in two fields"):
        index(Form(name=shared, email=shared))


def test_typing_in_a_nested_field_writes_back_at_its_path():
    t = app(Page(), lambda m: Col(Input(m.form.name), Input(m.form.email)))
    t.type("ana").press("tab").type("a@b")
    assert t.model.form.name.value == "ana" and t.model.form.email.value == "a@b"


def test_a_field_inside_a_tuple_of_models_is_written_back():
    t = app(Notes(), lambda m: Col(*(Input(r.note) for r in m.rows)))
    t.press("tab").type("!")
    assert [r.note.value for r in t.model.rows] == ["a", "b!"]


# ---------------------------------------------------------------- focus


def test_tab_follows_the_draw_order_and_changes_with_the_view():
    t = app(Two(), two_view)
    assert t.focus == ("first",)
    t.press("tab")
    assert t.focus == ("second",)
    t.press("tab")
    assert t.focus == ("first",)
    t.app.model = t.model.set(swapped=True)
    t.press("tab")  # now "second" is drawn first: tab goes from first (last) around to second
    assert t.focus == ("second",)
    t.press("shift+tab")
    assert t.focus == ("first",)


def test_a_click_focuses_the_widget_under_the_pointer():
    t = app(Two(), two_view)
    t.click("second")
    assert t.focus == ("second",)
    t.type("hi")
    assert t.model.second.value == "hi" and t.model.first.value == ""


def test_focus_effect_with_a_dotted_path_none_and_back():
    def jump(m):
        return m, fx.focus("form.email")

    def out(m):
        return m, fx.focus(None)

    def back(m):
        return m, fx.focus_back()

    update = Update()
    update.key("f2")(jump)
    update.key("f3")(out)
    update.key("f4")(back)
    t = app(Page(), lambda m: Col(Input(m.form.name), Input(m.form.email)), update)
    t.press("f2")
    assert t.focus == ("form", "email")
    t.press("f3").type("x")
    assert t.focus is None and t.model.form == Form()  # blurred: no field takes the key
    t.press("f4")
    assert t.focus == ("form", "email")  # back to the field focused before focus(None)


def test_when_the_focused_widget_disappears_the_focus_moves_to_the_nearest():
    def view(m):
        return Col(Input(m.first), *(() if m.swapped else (Input(m.second),)), Button("ok", on_click=out))

    def out(m):
        return m

    t = app(Two(), view)
    t.press("tab")
    assert t.focus == ("second",)
    t.app.model = t.model.set(swapped=True)  # "second" is not drawn any more
    t.send(Key("f9"))
    assert t.focus == ("#", "Button", 0)  # the button took its place in the draw order


def test_a_panel_lights_up_when_the_focus_is_inside():
    t = app(Two(), lambda m: Row(Panel(Input(m.first), title="a", width=20),
                                                Panel(Input(m.second), title="b", width=20)), size=(40, 4))
    lit = t.app._last.styles[0][0]  # top-left corner of the first panel
    other = t.app._last.styles[20][0]
    assert lit != other
    t.press("tab")
    assert t.app._last.styles[0][0] == other and t.app._last.styles[20][0] == lit


# ---------------------------------------------------------------- routing


def test_a_focused_input_takes_q_and_a_focused_list_lets_it_reach_the_app():
    update = Update()
    update.key("q")(quit_shortcut)
    t = app(Two(), lambda m: Col(Input(m.first), List(m.items)), update)
    t.press("q")
    assert t.model.first.value == "q" and t.model.log == ()
    t.press("tab", "q")
    assert t.model.log == (("quit",),)


def quit_shortcut(m: Two) -> Two:
    return logged(m, "quit")


def test_the_default_q_quits_only_when_no_widget_takes_it():
    t = app(Two(), lambda m: Col(Input(m.first), List(m.items)))
    t.press("q")
    assert t.running and t.model.first.value == "q"
    t.press("tab", "q")
    assert not t.running


def test_an_open_dropdown_keeps_the_keys_and_closes_on_an_outside_click():
    update = Update()
    update.key("down", "tab")(quit_shortcut)  # app shortcuts that would steal the keys
    t = app(Two(), lambda m: Col(Select(m.mode, on_change=changed), Input(m.first)), update, size=(30, 10))
    t.press("enter", "down", "tab")
    assert t.model.mode.open is False and t.model.log == () and t.focus == ("mode",)  # tab closed it
    t.press("enter", "down")
    assert t.model.mode.highlighted == 1 and t.model.log == ()
    t.click("first")  # outside: it closes, the focus stays
    assert t.model.mode.open is False and t.focus == ("mode",)
    t.press("enter", "down", "enter")
    assert t.model.mode.value == "manual" and t.model.log == (("mode", "manual"),)


def changed(m: Two, value) -> Two:
    return logged(m, "mode", value)


def test_paste_goes_to_the_focused_field():
    t = app(Two(), two_view)
    t.paste("hello")
    assert t.model.first.value == "hello"


def test_a_textarea_keeps_tab():
    class Doc(Model):
        body: Field = Field(multiline=True)
        title: Field = Field()

    t = app(Doc(), lambda m: Col(TextArea(m.body), Input(m.title)))
    t.press("tab")
    assert t.focus == ("body",) and t.model.body.value == "    "


# ---------------------------------------------------------------- callbacks


def add_one(m: Two) -> Two:
    return logged(m, "add")


def remove_item(m: Two, i: int) -> Two:
    return logged(m, "remove", i)


def saved(m: Two, text: str):
    return logged(m, "saved", text), fx.focus("second")


def test_button_callbacks_with_no_argument_and_with_value():
    t = app(Two(), lambda m: Row(Button("+", on_click=add_one, key="plus"),
                                 Button("x", on_click=remove_item, value=7, key="remove")))
    t.press("enter")
    t.click("remove")
    t.press(" ")
    assert t.model.log == (("add",), ("remove", 7), ("remove", 7))


def test_input_submit_with_the_text_and_a_returned_cmd():
    t = app(Two(), lambda m: Col(Input(m.first, on_submit=saved), Input(m.second)))
    t.type("milk").press("enter")
    assert t.model.log == (("saved", "milk"),) and t.focus == ("second",)


def test_plain_value_widgets_report_the_new_value():
    def view(m: Two):
        return Col(Checkbox(m.agree, "I accept", on_change=set_agree), Switch(m.dark, "dark", on_change=set_dark),
                   Slider(m.volume, on_change=set_volume))

    t = app(Two(), view)
    t.press(" ", "tab", "enter", "tab", "right", "right")
    assert t.model.agree and t.model.dark and t.model.volume == 52


def set_agree(m: Two, value: bool) -> Two:
    return m.set(agree=value)


def set_dark(m: Two, value: bool) -> Two:
    return m.set(dark=value)


def set_volume(m: Two, value: float) -> Two:
    return m.set(volume=value)


def test_a_list_selects_with_enter_and_click_and_scrolls_with_the_wheel():
    t = app(Two(), lambda m: List(m.items, on_pick=picked))
    t.press("down", "enter")
    assert t.model.items.index == 1 and t.model.log == (("picked", "y"),)
    t.send(Scroll(1, 0, 1))
    assert t.model.items.index == 2
    t.send(Click(2, 0))  # another item: marks it
    t.send(Click(2, 0))  # the marked one: selects it
    assert t.model.items.index == 0 and t.model.log[-1] == ("picked", "x")


def picked(m: Two, item) -> Two:
    return logged(m, "picked", item)


def test_a_list_of_plain_items_keeps_its_index_in_the_app_and_follows_the_item():
    class Names(Model):
        names: tuple = ("ana", "bia", "caio")
        log: tuple = ()

    def chosen(m: Names, name: str) -> Names:
        return m.set(log=(*m.log, name))

    t = app(Names(), lambda m: List(m.names, on_pick=chosen))
    t.press("down", "down")
    t.app.model = t.model.set(names=("zed", *t.model.names))  # new data: the mark stays on "caio"
    t.press("enter")
    assert t.model.log == ("caio",)


def test_list_state_operations():
    s = ListState(("a", "b", "c"), index=1)
    assert s.current == "b" and s.add("d").current == "d"
    assert s.remove("a").current == "b" and s.replace("B").items == ("a", "B", "c")
    assert s.keep(lambda x: x != "a").current == "b" and s.move(5).index == 2 and len(s) == 3


# ---------------------------------------------------------------- update: when=/unless=, mount, every


class Flags(Model):
    editing: bool = False
    busy: bool = False
    n: int = 0
    sub: Two = Two()


def bump(m: Flags) -> Flags:
    return m.set(n=m.n + 1)


def test_when_and_unless_take_a_field_name():
    update = Update()
    update.key("x", when="editing", unless="busy")(bump)
    assert update(Flags(), Key("x")).n == 0
    assert update(Flags(editing=True), Key("x")).n == 1
    assert update(Flags(editing=True, busy=True), Key("x")).n == 0


def test_mount_by_field_name():
    sub = Update()
    sub.key("a")(add_one)
    update = Update()
    update.mount("sub", sub)
    assert update(Flags(), Key("a")).sub.log == (("add",),)


def test_every_runs_while_its_condition_holds():
    update = Update()
    update.every(1, when="editing")(bump)
    t = Tester(App(Flags(), update, lambda m: Text(str(m.n))), (10, 2))
    t.tick()
    assert t.model.n == 0
    t.app.model = t.model.set(editing=True)
    t.tick()
    assert t.model.n == 1 and "1" in t.screen()


def test_app_with_keys_and_no_update():
    def inc(m: Flags) -> Flags:
        """add one"""
        return bump(m)

    t = Tester(App(Flags(), {"+": inc}, lambda m: Col(Text(str(m.n)), Footer())), (40, 3))
    t.press("+", "+")
    assert t.model.n == 2 and "+ add one" in t.screen() and "q quit" in t.screen()


def test_footer_shows_the_active_shortcuts_and_the_focused_widget_keys():
    update = Update()
    update.key("e", help="edit", when="editing")(bump)
    update.key("n", help="new")(bump)
    t = Tester(App(Flags(), update, lambda m: Col(List(("a", "b")), Footer())), (60, 4))
    assert "n new · ctrl+t theme · ↑/↓ move · enter select · q quit" in t.screen() and "edit" not in t.screen()


# ---------------------------------------------------------------- effects with callbacks


def yes(m: Two) -> Two:
    return logged(m, "yes")


def no(m: Two) -> Two:
    return logged(m, "no")


def got(m: Two, value) -> Two:
    return logged(m, "got", value)


def closed(m: Two) -> Two:
    return logged(m, "closed")


def opener(effect):
    def open_it(m):
        return m, effect

    update = Update()
    update.key("f1")(open_it)
    return Tester(App(Two(), update, lambda m: Text("base")), (80, 24))


@pytest.mark.parametrize(("effect", "keys", "expected"), [
    (fx.confirm("Sure?", on_yes=yes, on_no=no), ("y",), ("yes",)),
    (fx.confirm("Sure?", on_yes=yes, on_no=no), ("esc",), ("no",)),
    (fx.choose("Pick", ["a", "b"], on_pick=got, on_cancel=no), ("2",), ("got", "b")),
    (fx.prompt("Name?", on_submit=got, on_cancel=no), ("h", "i", "enter"), ("got", "hi")),
    (fx.prompt("Name?", on_submit=got, on_cancel=no), ("esc",), ("no",)),
    (fx.find([("open", "open", "o"), ("save", "save", "s")], on_pick=got), ("s", "enter"), ("got", "save")),
    (fx.alert("Done", on_close=closed), ("x",), ("closed",)),
    (fx.pick_theme(on_pick=got, on_cancel=no), ("esc",), ("no",)),
])
def test_dialog_callbacks(effect, keys, expected):
    t = opener(effect).press("f1", *keys)
    assert t.dialog is None and t.model.log == (expected,)


def test_settings_and_pickers_call_back():
    t = opener(fx.settings([Setting("sound", "Sound", True)], on_change=got, on_close=closed)).press("f1", " ", "esc")
    assert t.model.log[0][0] == "got" and t.model.log[0][1].key == "sound" and t.model.log[0][1].value is False
    assert t.model.log[-1] == ("closed",)
    t = opener(pick_date(on_pick=got, on_cancel=no)).press("f1", "enter")
    assert t.model.log[0][0] == "got"
    t = opener(pick_color(on_pick=got, on_cancel=no)).press("f1", "esc")
    assert t.model.log == (("no",),)


def test_a_dialog_with_callbacks_ignores_answers_it_has_no_callback_for():
    t = opener(fx.confirm("Sure?", on_yes=yes)).press("f1", "esc")
    assert t.model.log == () and t.dialog is None


def progress(m: Two, value) -> Two:
    return logged(m, "progress", value)


def failed(m: Two, error: str) -> Two:
    return logged(m, "failed", error)


def counting():
    yield 1
    yield 2
    return "done"


def broken():
    raise RuntimeError("boom")


def test_worker_callbacks():
    def start(m):
        return m, fx.work(counting, on_done=got, on_progress=progress, on_error=failed)

    update = Update()
    update.key("f1")(start)
    t = Tester(App(Two(), update, lambda m: Text("w")), cmds=True).press("f1")
    assert t.model.log == (("progress", 1), ("progress", 2), ("got", "done"))


def test_worker_error_callback():
    def start(m):
        return m, fx.work(broken, on_error=failed)

    update = Update()
    update.key("f1")(start)
    t = Tester(App(Two(), update, lambda m: Text("w")), cmds=True).press("f1")
    assert t.model.log == (("failed", "RuntimeError: boom"),)


def test_worker_cancel_callback_in_a_running_app():
    async def slow():
        await asyncio.sleep(10)

    def start(m):
        return m, fx.work(slow, on_cancel=no)

    def stop(m):
        from tuitela.core.worker import cancel

        return m, cancel()

    update = Update()
    update.key("f1")(start)
    update.key("f2")(stop)

    async def script(pilot):
        await pilot.press("f1")
        await pilot.press("f2")
        await pilot.pause(0.05)

    final = App(Two(), update, lambda m: Text("w")).run(autopilot=script, headless=True, size=(20, 3))
    assert final.log == (("no",),)


def test_work_calls_back_with_the_result():
    def start(m):
        return m, fx.work(lambda: 42, on_done=got)

    update = Update()
    update.key("f1")(start)
    t = Tester(App(Two(), update, lambda m: Text("w")), cmds=True).press("f1")
    assert t.model.log[0] == ("got", 42)


# ---------------------------------------------------------------- screens


class Detail(Model):
    note: Field = Field()
    depth: int = 1


def detail_view(m: Detail):
    return Col(Text(f"detail {m.depth}"), Input(m.note))


def detail_close(m: Detail):
    return m, fx.pop(m.note.value)


def detail_deeper(m: Detail):
    return m, fx.push(Detail(depth=m.depth + 1), detail_view, detail_update, on_close=inner_closed)


def inner_closed(m: Detail, value: str) -> Detail:
    return m.set(note=Field(m.note.value + "<" + value))


detail_update = Update()
detail_update.key("f2")(detail_close)
detail_update.key("f3")(detail_deeper)


def open_detail(m: Two):
    return m, fx.push(Detail(), detail_view, detail_update, on_close=detail_closed)


def detail_closed(m: Two, value: str) -> Two:
    return logged(m, "closed", value)


def test_screens_push_two_levels_pop_with_values_and_keep_their_focus():
    update = Update()
    update.key("f1")(open_detail)
    t = app(Two(), two_view, update)
    t.press("tab")  # the base screen's focus is on "second"
    t.press("f1").type("a")
    assert "detail 1" in t.screen() and t.model.note.value == "a"
    t.press("f3").type("b")
    assert "detail 2" in t.screen() and t.model.depth == 2
    t.press("f2")  # closes level 2: level 1 gets "b"
    assert t.model.depth == 1 and t.model.note.value == "a<b"
    t.press("f2")
    assert t.model.log == (("closed", "a<b"),) and t.focus == ("second",)
    t.type("z")
    assert t.model.second.value == "z"


def focus_first(m):
    return m, fx.focus("first")


def focus_second(m):
    return m, fx.focus("second")


def go_back(m):
    return m, fx.focus_back()


def open_inner(m):
    return m, fx.push(Detail(), detail_view, inner_update)


inner_update = Update()
inner_update.key("f2")(detail_close)
inner_update.key("f4")(go_back)


def test_focus_back_remembers_one_focus_per_screen():
    update = Update()
    update.key("f1")(open_inner)
    update.key("f5")(focus_first)
    update.key("f6")(focus_second)
    update.key("f4")(go_back)
    t = app(Two(), two_view, update)
    t.press("f5", "f6", "f1")  # base: first, then second; then a screen above
    t.press("f4")
    assert t.focus is None  # the pushed screen has no focus to go back to: the base's is not its own
    t.press("f2")  # pop: the base gets its focus and its own focus_back() again
    assert t.focus == ("second",)
    t.press("f4")
    assert t.focus == ("first",)


# ---------------------------------------------------------------- viewport, frame skip


def test_a_viewport_scrolls_by_itself_and_follows_the_focus():
    class Long(Model):
        fields: tuple = tuple(Line(Field(str(i))) for i in range(10))

    t = app(Long(), lambda m: Viewport(Col(*(Input(r.note) for r in m.fields))), size=(20, 3))
    def first_column(t: Tester) -> str:
        return "".join(line[0] for line in t.screen().split("\n"))

    assert first_column(t) == "012"
    t.press(*["tab"] * 5)  # the focused field comes into view
    assert first_column(t) == "345"
    t.send(Scroll(1, 1, -5))
    assert first_column(t) == "012"
    t.send(Scroll(1, 1, 50)).send(Scroll(1, 1, -1))  # clamped at the end: one notch up (WHEEL_LINES) shows at once
    assert first_column(t) == "456"


def test_a_no_op_key_draws_no_frame():
    async def script(pilot):
        before = pilot.app._last
        await pilot.press("f12")  # nothing handles it
        assert pilot.app._last is before
        await pilot.press("x")
        assert pilot.app._last is not before

    App(Two(), Update(), two_view).run(autopilot=script, headless=True, size=(20, 4))


def test_render_without_an_app_keeps_the_old_look():
    buf = render(Col(Input(Field("hi")), Button("b")), 10, 2)
    assert buf.cursor is not None and buf.widgets == []


def test_a_shortcut_clicked_in_the_footer_reaches_the_app_while_a_field_has_the_focus():
    update = Update()
    update.key("e", help="edit")(bump)
    t = Tester(App(Flags(), update, lambda m: Col(Input(Field()), Footer())), (40, 3))
    t.click(Press("e"))
    assert t.model.n == 1


def test_a_spinner_without_a_frame_asks_the_app_for_its_next_frame():
    t = Tester(App(Flags(), Update(), lambda m: Spinner()), (4, 1))
    assert t.app._last.refresh is not None and t.screen().strip()
    assert render(Spinner(), 4, 1).refresh is None  # without an App it is a still frame


class Part(Model):
    n: int = 0


def test_a_model_that_dies_at_exit_is_forgotten_without_the_module_globals(monkeypatch):
    """When the interpreter exits, a module's globals are already None by the time the last models die."""
    old = Part()
    wiring._succeed(old, Part(1))
    failures: list = []
    monkeypatch.setattr(sys, "unraisablehook", failures.append)
    monkeypatch.setattr(wiring, "_successors", None)
    del old
    gc.collect()
    assert failures == []


def test_a_long_line_of_edits_is_forgotten_without_recursion(capsys):
    class Count(Model):
        n: int = 0

    first = m = Count()
    before = len(wiring._successors)
    for i in range(3000):
        m = wiring.set_path(m, ("n",), i + 1)
    del first
    assert len(wiring._successors) == before and "RecursionError" not in capsys.readouterr().err
