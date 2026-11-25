"""Views that yield work wherever a view is called: App, screens, dialogs, Scope, Tester and run_inline."""

from tuitela import App, Button, Field, Input, Modal, Model, Panel, Row, Text, Update, confirm, pop, push, run_inline
from tuitela.layout.scope import Scope
from tuitela.testing import Tester


class Todos(Model):
    draft: Field = Field()
    items: tuple[str, ...] = ()
    cleared: int = 0


def add(m: Todos, text: str) -> Todos:
    return m.set(items=(*m.items, text), draft=Field())


def clear(m: Todos) -> Todos:
    return m.set(items=(), cleared=m.cleared + 1)


def ask_clear(m: Todos):
    return m, confirm("Clear all?", on_yes=clear)


def view(m: Todos):
    yield Text("todo")
    with Row(gap=1):
        yield Input(m.draft, on_submit=add, grow=1)
        yield Button("Clear", on_click=ask_clear, key="clear")
    with Panel(title="tasks"):
        yield from m.items
        yield Text("nothing yet") if not m.items else None


def test_the_app_draws_and_wires_a_yielding_view():
    t = Tester(App(Todos(), view), (40, 8))
    assert "nothing yet" in t.screen()
    t.type("milk").press("enter")
    assert t.model.items == ("milk",) and "milk" in t.screen() and "nothing yet" not in t.screen()


def test_a_dialog_over_a_yielding_view():
    t = Tester(App(Todos(items=("a",)), view), (40, 12))
    t.click("clear")
    assert t.dialog is not None and "Clear all?" in t.screen() and "todo" in t.screen()
    t.press("enter")  # the focus starts on "Cancel"
    assert t.dialog is None and t.model.items == ("a",)


class Details(Model):
    name: str = ""


def details_view(d: Details):
    yield Text(f"details of {d.name}")
    with Row():
        yield Button("Back", on_click=back)


def back(d: Details):
    return d, pop()


def open_details(m: Todos):
    return m, push(Details(name="milk"), details_view)


def shell_view(m: Todos):
    yield Button("Open", on_click=open_details, key="open")


def test_a_pushed_screen_may_yield():
    t = Tester(App(Todos(), Update(), shell_view), (40, 6))
    t.click("open")
    assert "details of milk" in t.screen()
    t.press("enter")
    assert "details of milk" not in t.screen()


def rename_view(d: Details):
    with Modal(title="Rename", width=30):
        yield Text(f"rename {d.name}?")
        with Row(gap=1):
            yield Button("Close", on_click=back)


def open_rename(m: Todos):
    return m, push(Details(name="milk"), rename_view, modal=True)


def dialog_shell(m: Todos):
    yield Text("below")
    yield Button("Rename", on_click=open_rename, key="rename")


def test_a_modal_screen_may_fill_its_modal_with_with():
    t = Tester(App(Todos(), Update(), dialog_shell), (40, 10))
    t.click("rename")
    assert t.dialog is not None and "rename milk?" in t.screen() and "Rename" in t.screen()
    t.press("enter")
    assert t.dialog is None and "rename milk?" not in t.screen()


def test_a_yielded_modal_is_centered_on_the_screen():
    t = Tester(App(Todos(), Update(), dialog_shell), (40, 15))
    rows = t.click("rename").screen().split("\n")[:15]
    top = next(i for i, row in enumerate(rows) if "┌─ Rename" in row)
    bottom = next(i for i, row in enumerate(rows) if "└" in row)
    assert top > 0 and abs(top - (len(rows) - 1 - bottom)) <= 1  # as much room above the window as below it


class Shell(Model):
    page: Todos = Todos()


def scoped_view(m: Shell):
    yield Text("shell")
    yield Scope(view(m.page), "page")


def test_a_yielding_view_inside_a_scope_works_on_the_sub_model():
    t = Tester(App(Shell(), scoped_view), (40, 8))
    t.type("eggs").press("enter")
    assert t.model.page.items == ("eggs",)


def test_run_inline_takes_a_yielding_view(monkeypatch):
    seen = []

    def fake_run(app: App) -> Todos:
        seen.append(app.frame((30, 10)).lines())
        return app.model

    monkeypatch.setattr(App, "run", fake_run)
    assert run_inline(Todos(), Update(), view) == Todos()
    assert any("todo" in line for line in seen[0])
