"""`App(settings=...)`: the look kept between runs (render/settings.py)."""

import json
import os
import sys
from pathlib import Path

import pytest

from tuitela import App, Text, fx, look
from tuitela.render import settings
from tuitela.testing import Tester


def view(model):
    return Text("hi")


def new_app(where):
    return App(None, view, settings=where)


def test_a_change_is_saved_and_the_next_app_loads_it(tmp_path):
    path = tmp_path / "look.json"
    t = Tester(new_app(path), (20, 3))
    t.send(fx.look(theme="nord", border="rounded", solid=True, tabs="pill").msg)
    assert json.loads(path.read_text()) == {
        **json.loads(path.read_text()), "theme": "nord", "border": "rounded", "solid": True, "tabs": "pill"}
    look.set(theme="tokyo-night", border="square", solid=False, tabs="line")
    new_app(path)
    assert (look.theme.name, look.border, look.solid, look.tabs) == ("nord", "rounded", True, "pill")


def test_nothing_is_written_when_the_option_is_off(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("HOME", str(tmp_path))
    t = Tester(App(None, view), (20, 3))
    t.send(fx.look(theme="nord").msg)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", "42", '"x"', "", "\x00\xff"])
def test_a_corrupt_or_wrong_shaped_file_is_ignored(tmp_path, content):
    path = tmp_path / "look.json"
    path.write_text(content, errors="ignore")
    before = repr(look)
    new_app(path)
    assert repr(look) == before


def test_unknown_names_unknown_keys_and_wrong_types_are_ignored(tmp_path):
    path = tmp_path / "look.json"
    path.write_text(json.dumps({"theme": "nope", "border": 3, "solid": "yes", "tabs": ["box"], "spinner": "nope",
                                "evil": "__import__('os')", "progress": "line"}))
    new_app(path)
    assert (look.theme.name, look.border, look.solid, look.tabs) == ("tokyo-night", "square", False, "line")
    assert (look.spinner, look.progress) == ("dots", "line")  # the one valid value still applies


def test_a_missing_file_is_fine(tmp_path):
    new_app(tmp_path / "none" / "look.json")


def test_the_write_is_atomic(tmp_path, monkeypatch):
    path = tmp_path / "look.json"
    path.write_text('{"theme": "nord"}')

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail)
    look.set(theme="dracula")
    with pytest.raises(OSError):
        settings.save(path)
    assert path.read_text() == '{"theme": "nord"}'  # the old file is whole
    assert [p.name for p in tmp_path.iterdir()] == ["look.json"]  # no temp file left behind


def test_a_failed_save_does_not_crash_the_app(tmp_path):
    folder = tmp_path / "file"
    folder.write_text("in the way")  # the folder of the settings cannot be created
    t = Tester(new_app(folder / "look.json"), (20, 3))
    t.send(fx.look(theme="nord").msg)
    assert look.theme.name == "nord"


def test_an_app_name_goes_to_the_user_config_folder(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "APPDATA"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    base = {"nt": tmp_path / "roaming", "darwin": tmp_path / "Library" / "Application Support"}
    where = base.get("nt" if os.name == "nt" else sys.platform, tmp_path / "xdg")
    assert settings.path("notes") == where / "notes" / "look.json"
    assert settings.path(Path("x.json")) == Path("x.json")


@pytest.mark.parametrize("name", ["", "..", "a/b", "a\\b", ".", "../x"])
def test_an_app_name_cannot_leave_the_config_folder(name):
    with pytest.raises(ValueError):
        settings.path(name)
