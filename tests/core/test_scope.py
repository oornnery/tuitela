"""`Scope`: callbacks, cmds and focus of a part of the view work on a sub-model."""

from tuitela import App, Button, Field, Input, Model, Update, col, confirm, focus, load
from tuitela.layout.scope import Scope
from tuitela.testing import Tester


class Page(Model):
    draft: Field = Field()
    saved: tuple[str, ...] = ()
    loaded: str = ""


class Shell(Model):
    pages: tuple[Page, ...] = (Page(), Page(draft=Field()))
    clicks: int = 0


def save(p: Page, text: str):
    return p.set(saved=(*p.saved, text), draft=Field()), focus("draft")


def ask(p: Page):
    return p, confirm("Clear?", on_yes=clear)


def clear(p: Page) -> Page:
    return p.set(saved=())


def fetch() -> str:
    return "data"


def fetched(p: Page, resource) -> Page:
    return p.set(loaded=resource.value)


def fetch_it(p: Page):
    return p, load(fetch, on_done=fetched)


def page_view(p: Page):
    return col(Input(p.draft, on_submit=save), Button("Clear", on_click=ask, key="clear"),
               Button("Load", on_click=fetch_it, key="load"))


def view(m: Shell):
    return col(Scope(page_view(m.pages[0]), ("pages", 0)), Scope(page_view(m.pages[1]), "pages.1"))


def open_shell() -> Tester:
    return Tester(App(Shell(), Update(), view), (60, 12), cmds=True)


def test_callback_gets_the_sub_model_and_writes_it_back():
    t = open_shell()
    t.press("tab", "tab", "tab").type("hi").press("enter")
    assert t.model.pages[1].saved == ("hi",) and t.model.pages[0].saved == ()


def test_focus_inside_a_scope_is_relative_to_it():
    t = open_shell()
    t.press("tab", "tab", "tab").type("hi").press("enter")
    assert t.focus == ("pages", 1, "draft")


def test_keys_are_relative_to_the_scope():
    t = open_shell()
    t.press("tab")
    assert t.focus == ("pages", 0, "clear")


def test_dialog_callbacks_inside_a_scope_get_the_sub_model():
    t = open_shell()
    t.app.model = t.model.set(pages=(Page(saved=("a",)), Page(draft=Field(), saved=("b",))))
    t.click(("pages", 0, "clear"))
    assert t.dialog is not None
    t.press("y")
    assert t.model.pages[0].saved == () and t.model.pages[1].saved == ("b",)


def test_load_on_done_inside_a_scope_gets_the_sub_model():
    t = open_shell()
    t.click(("pages", 1, "load"))
    assert t.model.pages[1].loaded == "data" and t.model.pages[0].loaded == ""


def nested_view(m: Shell):
    return Scope(Scope(page_view(m.pages[1]), (1,)), "pages")


def test_nested_scopes_add_up():
    t = Tester(App(Shell(), Update(), nested_view), (60, 12))
    t.type("ok").press("enter")
    assert t.model.pages[1].saved == ("ok",) and t.focus == ("pages", 1, "draft")
