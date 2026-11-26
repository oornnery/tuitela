"""Toasts: each one a box with a border in the color of its kind, its title on the top border and its subtitle
on the bottom one."""

import time

import pytest

from tuitela import App, Model, Style, Text, Toast, Toasts, Update, fx, render, render_to_string
from tuitela.core.app import Resize
from tuitela.testing import Tester


def test_a_toast_is_a_box_with_its_title_on_the_border():
    lines = render_to_string(Toasts([Toast("3 files written", "success", "Saved")], width=24), 24, 3).splitlines()
    assert lines == ["┌─ Saved ──────────────┐", "│ 3 files written      │", "└──────────────────────┘"]


def test_a_toast_without_a_title_has_a_plain_border():
    lines = render_to_string(Toasts([Toast("copied")], width=12), 12, 3).splitlines()
    assert lines == ["┌──────────┐", "│ copied   │", "└──────────┘"]


def test_the_border_and_the_title_take_the_color_of_the_kind():
    buf = render(Toasts([Toast("disk full", "error", "Failed")], width=20), 20, 3)
    assert buf.styles[0][0] == Style(fg="$error", bg="$surface").cell[0]  # the corner
    assert buf.styles[3] == Style(fg="$error", bg="$surface", bold=True).cell  # the title
    assert buf.styles[buf.w + 2] == Style(fg="$fg", bg="$surface").cell  # the message


def test_a_toast_shows_its_subtitle_on_the_bottom_border():
    note = fx.toast("3 files written", "success", "Saved", subtitle="2 s ago")
    lines = render_to_string(Toasts([note], width=24), 24, 3).splitlines()
    assert lines[2] == "└──────────── 2 s ago ─┘"


def test_toasts_stack_and_a_long_message_wraps_inside_its_box():
    items = [Toast("one"), Toast("a message that does not fit in one line", "warning", "Careful")]
    lines = render_to_string(Toasts(items, width=22), 22, 8).splitlines()
    assert lines[0].startswith("┌") and lines[2].startswith("└") and lines[3] == "┌─ Careful ──────────┐"
    assert lines[4] == "│ a message that does│" or "a message that" in lines[4]
    assert Toasts(items, width=22).measure(40) == (22, len(lines))


class Counter(Model):
    count: int = 0


def bump(m: Counter):
    return m.set(count=m.count + 1), fx.toast(f"now {m.count + 1}", "success", "Count", subtitle="ctrl+z undoes")


def counter_view(m: Counter):
    return Text(f"count {m.count}")


def test_the_app_draws_its_toasts_as_boxes_in_the_corner():
    t = Tester(App(Counter(), Update.from_keys({"+": bump}), counter_view), (50, 8))
    t.press("+")
    screen = t.screen().splitlines()
    top = next(i for i, line in enumerate(screen) if "─ Count ─" in line)
    assert "│ now 1" in screen[top + 1] and "ctrl+z undoes ─┘" in screen[top + 2]
    assert screen[top].rstrip().endswith("┐") and len(screen[top].rstrip()) == 50 - 2  # two columns from the edge


def place_of(t: Tester) -> tuple[int, int]:
    """(row, column) of the toast's top left corner on screen."""
    screen = t.screen().splitlines()
    row = next(i for i, line in enumerate(screen) if "─ Count ─" in line)
    return row, len(screen[row]) - len(screen[row].lstrip())


@pytest.mark.parametrize(("place", "row", "column"), [
    ("bottom-right", 3, 8), ("top-right", 2, 8), ("top-left", 2, 2), ("bottom-left", 3, 2), ("top", 2, 5),
    ("bottom", 3, 5),
])
def test_the_app_places_its_toasts_where_it_is_told(place, row, column):
    app = App(Counter(), Update.from_keys({"+": bump}), counter_view, toasts=place)
    t = Tester(app, (50, 8)).press("+")
    assert place_of(t) == (row, column)


def test_an_unknown_toast_place_is_refused():
    with pytest.raises(ValueError, match="toasts"):
        App(Counter(), counter_view, toasts="middle")  # ty: ignore[invalid-argument-type]


def test_a_toast_shows_no_bar_by_default():
    t = Tester(App(Counter(), Update.from_keys({"+": bump}), counter_view), (50, 8)).press("+")
    assert "━" not in t.screen()


def test_the_toast_bar_shrinks_as_the_time_runs_out(monkeypatch):
    clock = [1000.0]

    def now() -> float:
        return clock[0]

    monkeypatch.setattr(time, "monotonic", now)
    app = App(Counter(), Update.from_keys({"+": bump}), counter_view, toast_bar=True)
    t = Tester(app, (50, 8)).press("+")
    full = t.screen().count("━")
    clock[0] += 1.5  # half of the 3 seconds
    t.send(Resize(50, 8))
    assert full == 36 and t.screen().count("━") == full // 2


def test_a_toast_bar_drawn_without_an_app_is_full():
    text = render_to_string(Toasts([Toast("hi")], width=12, bar=True), 12, 4)
    assert text.splitlines()[2] == "│ ━━━━━━━━ │"
