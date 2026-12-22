"""The App's screenshot: the key saves under a stamped name, `screenshot(path)` where the app says."""

from tuitela import App, AppKeys, Model, Text, Update
from tuitela.core.effects import screenshot
from tuitela.testing import Tester


class Report(Model):
    path: str = ""
    count: int = 0


def report_view(m: Report):
    return Text(f"count {m.count}")


def save(m: Report):
    return m.set(count=m.count + 1), screenshot(m.path)


def app(path: str = "") -> Tester:
    update = Update()
    update.key("f1")(save)
    return Tester(App(Report(path=path), update, report_view, keys=AppKeys(screenshot="f12")), (12, 1))


def test_the_screenshot_effect_saves_the_frame_on_screen_where_the_app_says(tmp_path):
    t = app(str(tmp_path / "frame.txt"))
    t.press("f1")
    assert (tmp_path / "frame.txt").read_text(encoding="utf-8").strip() == "count 0"  # the frame it was asked on
    assert t.screen().startswith("count 1") and t.toasts == []  # quiet: a toast would be in the next one


def test_the_format_comes_from_the_suffix(tmp_path):
    app(str(tmp_path / "frame.svg")).press("f1")
    assert (tmp_path / "frame.svg").read_text(encoding="utf-8").startswith("<svg")


def test_a_path_that_cannot_be_written_shows_an_error_toast(tmp_path):
    t = app(str(tmp_path / "missing" / "frame.svg"))
    t.press("f1")
    assert not (tmp_path / "missing").exists() and t.toasts[0].startswith("could not save")


def test_the_key_keeps_its_stamped_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    t = app().press("f12")
    (shot,) = tmp_path.glob("tuitela-*.svg")
    assert shot.read_text(encoding="utf-8").startswith("<svg") and t.toasts == [shot.name]
