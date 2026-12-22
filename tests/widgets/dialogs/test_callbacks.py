"""Dialogs answer only through their callbacks: on_pick, on_cancel, on_change (settings) and on_close."""

from datetime import date
from pathlib import Path

import pytest

from tuitela import App, Model, Text, Update, look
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
    before = look.theme.name
    t.press("f1", "down")
    assert look.theme.name != before
    t.press("esc")
    assert look.theme.name == before and t.model.log == () and t.dialog is None


def test_a_numeric_setting_steps_within_its_range_and_shows_the_value():
    items = [Setting("volume", "Volume", 8, minimum=0, maximum=10, increment=2)]
    t = opener(settings(items, on_change=picked)).press("f1", "right", "right", "left")
    assert t.model.log == (Change("volume", 10), Change("volume", 8))  # at the maximum, right changes nothing
    assert "‹ 8 ›" in t.screen()
    t.press(" ")  # a number has no on/off
    assert len(t.model.log) == 2


def test_a_float_setting_does_not_drift_and_a_bad_range_raises():
    items = [Setting("gain", "Gain", 0.0, minimum=0.0, maximum=1.0, increment=0.1)]
    t = opener(settings(items, on_change=picked)).press("f1", *["right"] * 3)
    assert t.model.log[-1] == Change("gain", 0.3)
    for minimum, maximum, increment in ((0, None, 1), (5, 1, 1), (0, 3, 0)):
        with pytest.raises(ValueError):
            Setting("x", "X", 1, minimum=minimum, maximum=maximum, increment=increment)
    with pytest.raises(ValueError):
        Setting("x", "X", 11, minimum=0, maximum=10)


def test_the_theme_picker_keys_belong_to_a_widget():
    t = opener(pick_theme(on_pick=picked)).press("f1")
    assert t.focus == ("keys",)
    before = look.theme.name
    t.press("j", "k")
    assert look.theme.name == before
    t.press("enter")
    assert t.model.log == (before,) and t.dialog is None
