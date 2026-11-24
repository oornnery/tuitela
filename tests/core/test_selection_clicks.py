"""Double click selects a word, triple click a line, inside selectable areas: App(select=True)."""

from __future__ import annotations

from tuitela import App, Button, Panel, Text
from tuitela.core import app as app_module
from tuitela.core.app import Resize
from tuitela.core.keys import Click, MouseMove, Release
from tuitela.testing import Tester

SIZE = (80, 10)
TEXT = "alpha, beta  gamma\nsecond line"


def make(view, log=None) -> Tester:
    def update(m, msg):
        if log is not None and not isinstance(msg, Resize):  # the size at start: not part of these tests
            log.append(msg)
        return m

    return Tester(App(0, update, lambda _: view(), select=True), SIZE)


def panel():
    return Panel(Text(TEXT), selectable=True)  # text starts at (2, 1)


def clicks(t: Tester, x: int, y: int, count: int) -> Tester:
    for _ in range(count):
        t.send(Click(x, y)).send(Release(x, y))
    return t


def test_double_click_copies_the_word_under_the_pointer():
    t = clicks(make(panel), 4, 1, 2)
    assert t.app.selected_text == "alpha" and t.app.copied == "alpha"
    assert t.toasts == ["5 characters"]


def test_double_click_on_punctuation_and_on_spaces():
    t = clicks(make(panel), 7, 1, 2)  # the comma
    assert t.app.selected_text == ","
    t = clicks(make(panel), 14, 1, 2)  # the two spaces before "gamma": nothing to copy once trimmed
    assert t.app._selection.range.start == (13, 1) and t.app._selection.range.end == (14, 1)


def test_triple_click_copies_the_whole_line():
    t = clicks(make(panel), 4, 2, 3)
    assert t.app.selected_text == "second line"


def test_fourth_click_starts_a_new_series():
    log: list = []
    t = clicks(make(panel, log), 4, 1, 4)
    assert t.app._click[3] == 1 and t.app._selection.range is None
    assert [type(m) for m in log] == [Click, Release, Click, Release]  # the first and the fourth reach update


def test_single_click_still_reaches_update():
    log: list = []
    t = clicks(make(panel, log), 4, 1, 1)
    assert [type(m) for m in log] == [Click, Release] and t.app.selected_text is None


def test_clicks_on_other_cells_or_too_slow_are_not_a_series(monkeypatch):
    t = make(panel)
    t.send(Click(4, 1)).send(Release(4, 1)).send(Click(5, 1)).send(Release(5, 1))
    assert t.app.selected_text is None
    monkeypatch.setattr(app_module, "CLICK_SERIES_SECONDS", -1.0)
    clicks(t, 4, 1, 2)
    assert t.app.selected_text is None


def test_double_click_is_highlighted_and_moves_do_not_shrink_it():
    t = make(panel)
    plain = list(t.app._last.styles)
    t.send(Click(4, 1)).send(Release(4, 1)).send(Click(4, 1)).send(MouseMove(4, 1, "left"))
    assert t.app._last.styles[1 * SIZE[0] + 6] != plain[1 * SIZE[0] + 6]
    t.send(Release(4, 1))
    assert t.app.selected_text == "alpha"


def test_double_click_on_a_target_inside_the_area_goes_to_update():
    log: list = []
    t = make(lambda: Panel(Text("text"), Button("Go", id="go"), selectable=True), log)
    t.click("go").click("go")
    assert [m.target for m in log if isinstance(m, Click)] == ["go", "go"]
    assert t.app.selected_text is None


def test_wide_characters_count_as_word_characters():
    t = clicks(make(lambda: Panel(Text("日本 ok"), selectable=True)), 3, 1, 2)
    assert t.app.selected_text == "日本"


def test_pilot_double_click_selects_a_word():
    app = App(0, lambda m, msg: m, lambda _: panel(), select=True)

    async def script(pilot):
        await pilot.send(Click(10, 1), Release(10, 1), Click(10, 1), Release(10, 1))

    app.run(autopilot=script, headless=True)
    assert app.selected_text == "beta"
