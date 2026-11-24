"""Dialogs are modal screens: `push(..., modal=True)` with real widgets; esc, ctrl+c and a click outside close them."""

from dataclasses import dataclass

from tuitela import (
    App,
    Button,
    Field,
    Input,
    Modal,
    Model,
    Text,
    Update,
    col,
    confirm,
    current_theme,
    pop,
    prompt,
    push,
)
from tuitela.testing import Tester


class Doc(Model):
    title: Field = Field("draft")
    log: tuple = ()
    results: tuple = ()


class Rename(Model):
    name: Field = Field()


@dataclass(frozen=True)
class Result:
    value: str


def rename_view(r: Rename):
    return Modal(Input(r.name, on_submit=submitted), Button("Clear", key="clear", on_click=cleared), title="Rename")


def submitted(r: Rename, text: str):
    return r, pop(text)


def cleared(r: Rename):
    return r.set(name=Field())


def renamed(m: Doc, text: str | None):
    return m.set(log=(*m.log, text))


def ask_name(m: Doc):
    return m, push(Rename(Field(m.title.value)), rename_view, on_close=renamed, modal=True)


def ask_name_on_the_button(m: Doc):
    return m, push(Rename(Field(m.title.value)), rename_view, on_close=renamed, modal=True, focus="clear")


def deleted(m: Doc):
    return m.set(log=(*m.log, "deleted"))


def ask_delete(m: Doc):
    return m, confirm("Delete?", on_yes=deleted)


def got_result(m: Doc, msg: Result):
    return m.set(results=(*m.results, msg.value))


def saved(m: Doc):
    return m.set(log=(*m.log, "saved"))


def doc_view(m: Doc):
    return col(Text("doc"), Button("Save", key="save", on_click=saved), Button("Quit", key="leave", on_click=saved))


def open_doc(**options) -> Tester:
    update = Update()
    update.key("r")(ask_name)
    update.key("b")(ask_name_on_the_button)
    update.key("d")(ask_delete)
    update.on(Result)(got_result)
    return Tester(App(Doc(), update, doc_view, **options), (60, 16))


def test_a_custom_dialog_answers_with_pop_and_closes_on_esc():
    t = open_doc().press("r")
    assert isinstance(t.dialog, Rename) and t.focus == ("name",)
    t.type("!").press("enter")
    assert t.dialog is None and t.model.log == ("draft!",)
    t.press("r", "esc")
    assert t.dialog is None and t.model.log == ("draft!", None)


def test_a_click_outside_the_modal_closes_it_and_the_focus_comes_back():
    t = open_doc().press("tab")
    assert t.focus == ("leave",)
    t.press("r").click("backdrop")
    assert t.dialog is None and t.model.log == (None,) and t.focus == ("leave",)


def test_push_focus_names_the_widget_focused_first():
    t = open_doc().press("b")
    assert t.focus == ("clear",)
    t.press("enter")
    assert t.dialog.name.value == ""


def ask_clear(r: Rename):
    return r, confirm("Clear the name?", on_yes=cleared)


def test_dialogs_stack_and_esc_closes_only_the_top_one():
    update = Update()
    update.key("ctrl+d")(ask_clear)

    def rename_with_delete(m: Doc):
        return m, push(Rename(), rename_view, update, on_close=renamed, modal=True)

    main = Update()
    main.key("r")(rename_with_delete)
    t = Tester(App(Doc(), main, doc_view), (60, 16)).press("r").type("ana").press("ctrl+d")
    assert "Clear the name?" in t.screen()
    t.press("esc")
    assert t.dialog.name.value == "ana" and "Clear the name?" not in t.screen()
    t.press("ctrl+d", "y")  # the confirm's callback runs on the dialog that opened it
    assert t.dialog.name.value == "" and t.model.log == ()


def test_the_quit_and_theme_keys_wait_while_a_dialog_is_open():
    t = open_doc().press("d", "q")
    assert t.running and "Delete?" in t.screen()
    theme = current_theme().name
    t.press("ctrl+t")
    assert current_theme().name == theme and "Theme" not in t.screen()


def test_ctrl_c_closes_the_dialog_and_the_next_one_quits():
    t = open_doc().press("d", "ctrl+c")
    assert t.running and t.dialog is None and t.model.log == ()
    assert not t.press("ctrl+c").running


def test_messages_that_are_not_input_reach_the_screen_under_the_dialog():
    t = open_doc().press("d").send(Result("loaded"))
    assert t.dialog is not None and t.model.results == ("loaded",)


def test_a_dialog_answers_the_screen_that_opened_it():
    def details_view(m: Doc):
        return Text(f"details {m.log}")

    def open_details(m: Doc):
        return m, push(Doc(), details_view, update)

    update = Update()
    update.key("d")(ask_delete)
    main = Update()
    main.key("o")(open_details)
    t = Tester(App(Doc(), main, doc_view), (60, 16)).press("o", "d", "y")
    assert t.model.log == ("deleted",) and t.app.base_model().log == ()


def test_prompt_is_a_modal_input():
    t = open_doc()
    t.app.update.key("p")(lambda m: (m, prompt("Name?", text="ana", on_submit=renamed)))
    t.press("p")
    assert t.focus == ("field",)
    t.type("!").press("enter")
    assert t.model.log == ("ana!",)
