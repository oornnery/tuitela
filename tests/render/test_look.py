"""`look` (the library-wide settings), `fx.look` (the same as an effect) and the `fx` namespace."""

import pytest

import tuitela
from tuitela import App, Model, SetLook, Text, Update, fx, look
from tuitela.testing import Tester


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
