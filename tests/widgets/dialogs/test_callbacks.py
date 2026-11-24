"""Dialogs answer only through their callbacks: on_pick, on_cancel, on_change (settings) and on_close."""

from datetime import date
from pathlib import Path

from tuitela import App, Key, Model, Text, Update
from tuitela.core.effects import Call, Change, pick_theme
from tuitela.testing import Tester
from tuitela.widgets.dialogs.color import pick_color
from tuitela.widgets.dialogs.date import pick_date
from tuitela.widgets.dialogs.file import pick_file
from tuitela.widgets.dialogs.settings import Setting, settings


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


def test_a_dialog_returns_the_call_of_its_callback_and_nothing_without_one():
    dialog = pick_date(date(2024, 1, 1), on_pick=picked).dialog
    _, out = dialog.handle(Key("enter"))
    assert out == [Call(picked, date(2024, 1, 1))]
    assert dialog.handle(Key("esc")) == (None, [])  # no on_cancel: the answer goes nowhere
    _, out = pick_color(on_cancel=cancelled).dialog.handle(Key("enter"))
    assert out == []
    _, out = pick_theme(on_pick=picked).dialog.handle(Key("esc"))
    assert [type(o).__name__ for o in out] == ["SetTheme"]  # the preview is undone; no on_cancel to call
