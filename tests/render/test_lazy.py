"""lazy(fn, *args): the subtree is built again only when its arguments change."""

from tuitela import App, Col, Field, Input, Model, Text, Update, Viewport
from tuitela.render.node import lazy, render, render_to_string
from tuitela.testing import Tester


class Counter:
    """A view function that counts its calls."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, label: str, n: int = 0) -> Text:
        self.calls += 1
        return Text(f"{label} {n}")


def test_equal_arguments_reuse_the_last_subtree():
    part = Counter()
    first = lazy(part, "a", 1)
    assert lazy(part, "a", 1) is first and part.calls == 1
    changed = lazy(part, "a", 2)
    assert changed is not first and part.calls == 2
    assert render_to_string(changed, 10, 1) == "a 2"


def test_each_key_keeps_its_own_subtree():
    part = Counter()
    rows = [lazy(part, f"row {i}", key=i) for i in range(3)]
    again = [lazy(part, f"row {i}", key=i) for i in range(3)]
    assert part.calls == 3 and all(a is b for a, b in zip(rows, again, strict=True))


def test_a_string_result_becomes_text():
    assert render_to_string(lazy(lambda s: s, "plain"), 10, 1) == "plain"


def test_a_lazy_view_draws_the_same_as_a_plain_one():
    part = Counter()

    def view(lazy_parts: bool, n: int):
        parts = [lazy(part, "item", i, key=("same", i)) if lazy_parts else part("item", i) for i in range(20)]
        return Col(Text(f"top {n}"), *parts)

    for n in range(3):
        a, b = render(view(False, n), 20, 10), render(view(True, n), 20, 10)
        assert (a.chars, a.styles) == (b.chars, b.styles)


class Form(Model):
    name: Field = Field()
    title: str = "profile"


def card(title: str, name: Field):
    return Col(Text(title), Input(name))


def scrolled(title: str):
    return Viewport(Col(*(Text(f"{title} line {i}") for i in range(30))), key="log", height=4)


def test_widgets_inside_a_lazy_part_keep_working():
    app = App(Form(), Update(), lambda m: lazy(card, m.title, m.name))
    t = Tester(app, size=(30, 4))
    t.press("tab").type("ana")
    assert t.model.name.text == "ana"
    assert "ana" in t.screen()


def test_a_reused_viewport_still_scrolls():
    app = App(Form(), Update(), lambda m: lazy(scrolled, m.title))
    t = Tester(app, size=(30, 4))
    assert "profile line 0" in t.screen()
    t.scroll(2)
    assert "profile line 0" not in t.screen() and "profile line 6" in t.screen()


def test_two_apps_keep_their_own_slots():
    part = Counter()

    def view(m):
        return lazy(part, m.title)

    a = Tester(App(Form(title="a"), Update(), view), size=(10, 1))
    b = Tester(App(Form(title="b"), Update(), view), size=(10, 1))
    assert part.calls == 2
    for t in (a, b, a, b):  # frames of the two apps in turn: each finds its own subtree
        t.app.frame(t.size)
    assert part.calls == 2
    assert a.screen() == "a 0" and b.screen() == "b 0"
