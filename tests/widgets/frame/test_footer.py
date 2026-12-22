"""`Footer()` dims the app's shortcuts that the focused widget takes first (a text field types them)."""

from __future__ import annotations

from tuitela import App, Col, Dock, Field, Footer, Input, Model, Text, Update, fx
from tuitela.core.keys import Press
from tuitela.testing import Tester

SIZE = (60, 3)


class Notes(Model):
    note: Field = Field()
    added: int = 0
    saved: int = 0


def add(m: Notes) -> Notes:
    """add"""
    return m.set(added=m.added + 1)


def save(m: Notes) -> Notes:
    """save"""
    return m.set(saved=m.saved + 1)


def unfocus(m: Notes):
    """unfocus"""
    return m, fx.focus(None)


UPDATE = Update.from_keys({"a": add, "ctrl+s": save, "f2": unfocus})


def column(m: Notes):
    return Col(Input(m.note), Footer())


def docked(m: Notes):  # the footer is drawn before the field
    return Dock(Input(m.note), bottom=Footer())


def plain(m: Notes):
    return Col(Text("x"), Footer())


def dimmed(t: Tester, key: str, desc: str) -> bool:
    """True when the footer draws the shortcut's key like its description (both `$muted`)."""
    y, line = next((y, line) for y, line in enumerate(t.screen().split("\n")) if " · " in line)
    x = y * SIZE[0] + line.index(f"{key} {desc}")
    return t.app._last.styles[x] == t.app._last.styles[x + len(key) + 1]


def test_a_shortcut_the_focused_field_types_is_dimmed_and_others_are_not():
    t = Tester(App(Notes(), UPDATE, column), SIZE)
    assert t.focus == ("note",)
    assert dimmed(t, "a", "add")
    assert not dimmed(t, "ctrl+s", "save") and not dimmed(t, "f2", "unfocus")


def test_a_footer_drawn_before_the_field_dims_the_same_shortcuts():
    t = Tester(App(Notes(), UPDATE, docked), SIZE)
    t.type("hi")  # the first frame gives the focus after the footer is drawn: from the next one on
    assert dimmed(t, "a", "add") and not dimmed(t, "ctrl+s", "save")


def test_without_a_focused_field_no_shortcut_is_dimmed():
    t = Tester(App(Notes(), UPDATE, column), SIZE)
    t.press("f2")
    assert t.focus is None
    assert not dimmed(t, "a", "add") and not dimmed(t, "ctrl+s", "save")


def test_a_dimmed_shortcut_still_runs_when_clicked():
    t = Tester(App(Notes(), UPDATE, column), SIZE)
    t.click(Press("a"))
    assert t.model.added == 1 and t.model.note.value == ""
    t.press("a")
    assert t.model.added == 1 and t.model.note.value == "a"  # the key itself goes to the field


def test_a_text_only_footer_has_nothing_to_dim():
    t = Tester(App(Notes(), UPDATE, plain), SIZE)
    assert not dimmed(t, "a", "add")


# ---------------------------------------------------------------- shortcuts the app keeps


def close_tab(m: Notes) -> Notes:
    """close tab"""
    return m.set(saved=m.saved + 1)


def kept_update() -> Update:
    update = Update()
    update.key("ctrl+w", help="close tab", keep=True)(close_tab)
    update.key("ctrl+u", help="add")(add)
    return update


def test_a_kept_shortcut_runs_while_a_field_that_takes_the_key_has_the_focus():
    t = Tester(App(Notes(note=Field("one two")), kept_update(), column), SIZE)
    assert t.focus == ("note",)
    t.press("ctrl+w")
    assert t.model.saved == 1 and t.model.note.value == "one two"  # the field did not delete a word
    t.press("ctrl+u")
    assert t.model.added == 0 and t.model.note.value == ""  # not kept: the field takes it, as before


def test_a_kept_shortcut_is_not_dimmed_in_the_footer():
    t = Tester(App(Notes(), kept_update(), column), SIZE)
    assert not dimmed(t, "ctrl+w", "close tab")
    assert dimmed(t, "ctrl+u", "add")


def test_a_kept_shortcut_of_a_mounted_update_is_kept_too():
    update = Update()
    update.mount(kept_update())
    t = Tester(App(Notes(note=Field("one two")), update, column), SIZE)
    t.press("ctrl+w")
    assert t.model.saved == 1 and t.model.note.value == "one two"
