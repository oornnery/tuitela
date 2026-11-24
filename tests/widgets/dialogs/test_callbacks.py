"""Dialogs answer only through their callbacks: on_pick, on_cancel, on_change (settings) and on_close."""

from datetime import date
from pathlib import Path

from tuitela import App, Model, Text, Update, current_theme
from tuitela.testing import Tester
from tuitela.widgets.dialogs.color import pick_color
from tuitela.widgets.dialogs.date import pick_date
from tuitela.widgets.dialogs.file import pick_file
from tuitela.widgets.dialogs.settings import Change, Setting, settings
from tuitela.widgets.dialogs.theme import pick_theme


class Doc(Model):
    log: tuple = ()


def picked(m: Doc, value) -> Doc:
    return m.set(log=(*m.log, value))


def cancelled(m: Doc) -> Doc:
    return m.set(log=(*m.log, "cancel"))


def closed(m: Doc) -> Doc:
    return m.set(log=(*m.log, "close"))


def background(m: Doc):
    return Text("background")


def opener(dialog) -> Tester:
    def open_dialog(m: Doc):
        return m, dialog

    update = Update()
    update.key("f1")(open_dialog)
    return Tester(App(Doc(), update, background), (80, 24))


def test_pick_file_calls_on_pick_with_the_path_and_on_cancel(tmp_path: Path):
    (tmp_path / "notes.txt").write_text("x")
    t = opener(pick_file(tmp_path, on_pick=picked, on_cancel=cancelled)).press("f1", "enter")
    assert t.model.log == (tmp_path / "notes.txt",) and t.dialog is None
    t.press("f1", "esc")
    assert t.model.log[-1] == "cancel"


def test_settings_calls_on_change_with_a_change_and_on_close():
    items = [Setting("sound", "Sound", True), Setting("mode", "Mode", "a", options=("a", "b"))]
    t = opener(settings(items, on_change=picked, on_close=closed)).press("f1", " ", "down", "right", "esc")
    assert t.model.log == (Change("sound", False), Change("mode", "b"), "close")


def test_a_dialog_calls_only_the_callbacks_it_was_given():
    t = opener(pick_date(date(2024, 1, 1), on_pick=picked)).press("f1", "enter")
    assert t.model.log == (date(2024, 1, 1),)
    t.press("f1", "esc")  # no on_cancel: the answer goes nowhere
    assert t.model.log == (date(2024, 1, 1),) and t.dialog is None
    t = opener(pick_color(on_cancel=cancelled)).press("f1", "enter")
    assert t.model.log == () and t.dialog is None


def test_the_theme_picker_undoes_its_preview_on_esc():
    t = opener(pick_theme(on_pick=picked))
    before = current_theme().name
    t.press("f1", "down")
    assert current_theme().name != before
    t.press("esc")
    assert current_theme().name == before and t.model.log == () and t.dialog is None
