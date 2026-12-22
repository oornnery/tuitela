"""`look` (the library-wide settings), `fx.look` (the same as an effect) and the `fx` namespace."""

from typing import Any

import pytest

import tuitela
from tuitela import (
    App,
    Col,
    Field,
    Input,
    Model,
    Paginator,
    Progress,
    SetLook,
    Spinner,
    Table,
    TableState,
    Tabs,
    Text,
    Tree,
    TreeNode,
    TreeState,
    Update,
    fx,
    look,
    render_to_string,
)
from tuitela.render.look import set_defaults
from tuitela.testing import Tester
from tuitela.widgets.feedback.spinner import SPINNERS


def test_look_set_changes_only_what_is_given():
    look.set(theme="nord", border="rounded")
    assert (look.theme.name, look.border) == ("nord", "rounded")
    look.set(solid=True, colors="256")
    assert (look.theme.name, look.border, look.solid, look.colors) == ("nord", "rounded", True, "256")


@pytest.mark.parametrize("bad", [{"theme": "nope"}, {"border": "wavy"}, {"colors": "lots"}])
def test_look_set_refuses_unknown_values(bad):
    with pytest.raises(ValueError, match="unknown"):
        look.set(**bad)


def test_the_app_theme_and_border_are_a_shortcut_for_look():
    App(Model(), Update(), Text, theme="dracula", border="double")
    assert (look.theme.name, look.border) == ("dracula", "double")


class Seen(Model):
    looks: tuple = ()


update = Update()


@update.key("d")
def dark(m: Seen):
    return m, fx.look(theme="dracula", solid=True)


@update.on(SetLook)
def seen(m: Seen, msg: SetLook) -> Seen:
    return m.set(looks=(*m.looks, msg.theme))


def test_fx_look_applies_and_reaches_the_update():
    look.set(theme="tokyo-night")
    t = Tester(App(Seen(), update, lambda m: Text(look.theme.name)), (20, 1))
    t.press("d")
    assert look.theme.name == "dracula" and look.solid
    assert t.model.looks == ("dracula",) and "dracula" in t.screen()


def test_fx_holds_every_effect_and_the_top_holds_none_of_them():
    names = dir(fx)
    assert {"toast", "confirm", "work", "pick_file", "look", "quit"} <= set(names)
    assert all(callable(getattr(fx, name)) for name in names)
    assert set(names) & set(tuitela.__all__) == {"look"}  # the object; `fx.look` is the effect
    with pytest.raises(AttributeError):
        fx.nothing  # noqa: B018


DEFAULTS: dict[str, Any] = {"tabs": "line", "input": "plain", "progress": "bar", "spinner": "dots", "grid": "header",
                            "guides": "normal", "paginator": "dots"}
CHANGED: dict[str, Any] = {"tabs": "pill", "input": "box", "progress": "segments", "spinner": "arc", "grid": "full",
                           "guides": "bold", "paginator": "numbers"}


def test_the_widget_defaults_start_as_the_widgets_own_looks():
    assert {name: getattr(look, name) for name in DEFAULTS} == DEFAULTS


def test_look_set_changes_every_widget_default():
    look.set(**CHANGED)
    assert {name: getattr(look, name) for name in CHANGED} == CHANGED
    assert "tabs='pill'" in repr(look)


@pytest.mark.parametrize("name", sorted(DEFAULTS))
def test_an_unknown_widget_default_raises_and_changes_nothing(name):
    look.set(theme="tokyo-night")
    wrong: dict[str, Any] = {name: "wavy"}
    with pytest.raises(ValueError, match=f"unknown {name}"):
        look.set(theme="nord", **wrong)
    assert getattr(look, name) == DEFAULTS[name] and look.theme.name == "tokyo-night"


TABS = ("One", "Two", "Three")
ROOTS = (TreeNode("root", children=(TreeNode("a"), TreeNode("b"))),)
BUILDERS = {  # each widget with its own option given (or None: the library's)
    "tabs": lambda own: Tabs(TABS, look=own),
    "input": lambda own: Input(Field("hi"), look=own, label="Name"),
    "progress": lambda own: Progress(0.5, look=own),
    "grid": lambda own: Table(TableState(("a", "b"), ((1, 2), (3, 4))), grid=own),
    "guides": lambda own: Tree(TreeState(ROOTS, expanded=frozenset({"root"})), guides=own),
    "paginator": lambda own: Paginator(1, 4, kind=own),
}


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_a_widget_follows_the_default_and_its_own_option_wins(name):
    build = BUILDERS[name]
    own = render_to_string(build(CHANGED[name]), 30, 6)
    plain = render_to_string(build(DEFAULTS[name]), 30, 6)
    assert own != plain
    assert render_to_string(build(None), 30, 6) == plain
    look.set(**{name: CHANGED[name]})
    assert render_to_string(build(None), 30, 6) == own
    assert render_to_string(build(DEFAULTS[name]), 30, 6) == plain


def test_a_spinner_follows_the_default_kind_and_its_own_wins():
    look.set(spinner="arc")
    assert Spinner().frames == SPINNERS["arc"]
    assert Spinner(kind="line").frames == SPINNERS["line"]


class Shown(Model):
    names: tuple[str, ...] = ("One", "Two")


shown = Update()


@shown.key("p")
def pills(m: Shown):
    return m, fx.look(tabs="pill", progress="segments")


def shown_view(m: Shown):
    yield Tabs(m.names)
    yield Progress(0.5)


def test_fx_look_redraws_the_widgets_with_the_new_defaults():
    t = Tester(App(Shown(), shown, shown_view), (30, 4))
    before = t.screen()
    t.press("p")
    assert (look.tabs, look.progress) == ("pill", "segments") and t.screen() != before
    assert t.screen().rstrip("\n") == render_to_string(Col(*shown_view(Shown())), 30, 4)


def test_look_choices_lists_what_each_default_accepts():
    assert look.choices["tabs"] == ("line", "box", "pill")
    assert set(look.choices) == {"tabs", "input", "progress", "spinner", "grid", "guides", "paginator"}
    for name, values in look.choices.items():
        set_defaults(**{name: values[-1]})  # every listed value is accepted
