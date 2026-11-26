"""Toasts: each one a box with a border in the color of its kind, its title on the top border and its subtitle
on the bottom one."""

from tuitela import App, Model, Style, Text, Toast, Toasts, Update, fx, render, render_to_string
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
