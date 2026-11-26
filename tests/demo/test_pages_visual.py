"""The Visual pages of the gallery, each run on its own: keyboard, mouse and the animations on the App's clock."""

import time

import pytest

from tuitela import TimerState, render_to_string
from tuitela.demo.pages.visual import (
    animations,
    bigtext,
    charts,
    dashboard,
    diagrams,
    effects,
    graphics,
    logo,
    nodes,
    options,
    timers,
    variants,
    widgets,
)

COUNTDOWN_PANEL_ROWS = 2  # the title and the time; the gauge below is tall


class Clock:
    """A monotonic clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = time.monotonic()  # the real one: states made at import time read it

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(time, "monotonic", fake)
    return fake


def later(t, clock: Clock, seconds: float, steps: int = 10):
    """Move the clock forward in steps, drawing a frame at each one."""
    start = clock.now
    for step in range(1, steps + 1):
        # from `start`, not by adding: summed steps drift (2 s became 1.9999999995 on Windows, whose monotonic clock
        # is larger) and the countdown, rounded up, showed one second more
        clock.now = start + seconds * step / steps
        t.resize(*t.size)  # the Tester runs the callbacks the frame reported (a timer that ran out)
    return t


def countdown_report(t, clock: Clock) -> str:
    """What a failing countdown check needs: the panel as drawn, the timer and the clock it was read with."""
    lines = t.screen().splitlines()
    top = next((i for i, line in enumerate(lines) if "Countdown: " in line), 0)
    left = max(0, lines[top].find("Countdown: ") - 2)
    panel = "\n".join(line[left:] for line in lines[top:top + COUNTDOWN_PANEL_ROWS])
    timer = t.model.timer
    return (f"countdown panel:\n{panel}\ntimer={timer!r} clock={clock.now!r} left={timer.left(clock.now)!r} "
            f"running={t.running} toasts={t.toasts}")


def test_charts_sample_and_approach_the_target(open_page):
    t = open_page(charts.PAGE)
    t.press(" ")
    for _ in range(5):
        t.tick()
    assert t.model.t == 5 and 0 < t.model.progress < charts.TARGETS[1]


def test_dashboard_sections_open_and_all_toggle(open_page):
    t = open_page(dashboard.PAGE)
    t.tick()
    assert t.model.t == 1 and "Search is slower" in t.screen()
    t.press("tab", "enter")
    assert t.model.services.open and "e-mail" in t.screen()
    t.press("a")
    assert not (t.model.summary.open or t.model.services.open or t.model.load.open)


def test_diagrams_redraw_while_typing_and_marks_a_node(open_page):
    t = open_page(diagrams.PAGE)
    assert "Ready?" in t.screen()
    t.press("shift+tab", "right", "enter")  # from the tabs back to the drawing
    assert t.model.selected is not None
    t.press("f2")
    assert "Database" in t.screen() and t.model.selected is None
    t.press("tab", "tab", "enter").type("x y")  # the tabs, then the text: a new line
    assert "line 7" in t.screen()  # invalid text becomes an error message, not an exception


def test_graphics_sections_qr_follows_the_text_and_the_ball_moves(open_page):
    t = open_page(graphics.PAGE)
    assert t.app.update.timers(t.model)  # the ball moves only while the canvas shows
    t.tick()
    assert "step 1" in t.screen()
    t.press("right", "right", "tab")
    assert not t.app.update.timers(t.model)
    before = t.screen()
    t.type("x")
    assert t.model.text.value == "https://example.comx" and t.screen() != before


def test_nodes_change_reaches_the_callback(open_page):
    t = open_page(nodes.PAGE, (100, 30))
    assert "Read CSV" in t.screen() and "Bar chart" in t.screen()
    t.press("tab", "delete")
    assert t.model.status.startswith("removed") and len(t.model.editor.boxes) == len(nodes.BOXES) - 1
    t.press("o")
    assert t.model.status == "arranged"


def test_timers_count_by_themselves_and_the_countdown_rings(open_page, clock):
    t = open_page(timers.PAGE)
    t.press(" ", "c")
    assert t.model.watch.running and t.model.timer.running
    later(t, clock, 2)
    assert "00:08" in t.screen(), countdown_report(t, clock)
    later(t, clock, timers.COUNTDOWN)
    assert t.model.rings == 1 and t.toasts[-1] == "time is up"
    later(t, clock, 1)
    assert t.model.rings == 1  # once per run
    t.press("r")
    assert t.model.watch == TimerState() and not t.model.timer.running


def test_timers_tasks_show_their_count_rate_and_eta_until_they_finish(open_page, clock):
    t = open_page(timers.PAGE)
    t.press("t")
    assert t.model.working
    clock.now += 2
    t.tick()
    copy = next(line for line in t.screen().splitlines() if "copy " in line)
    assert "6/120" in copy and "3.0/s" in copy and "00:38" in copy  # 114 left at 3 a second
    for _ in range(int(max(task.total for task in timers.TASKS))):
        t.tick()
    assert all(task.finished for task in t.model.tasks) and not t.model.working


def test_animations_play_on_the_clock_and_restart(open_page, clock):
    t = open_page(animations.PAGE)
    assert "  0%" in t.screen()
    later(t, clock, len(animations.MESSAGE) / animations.FPS * 3)  # the typing (12 letters a second) is last
    assert "100%" in t.screen() and animations.MESSAGE in t.screen()
    t.press(" ")
    later(t, clock, 0.01, 1)
    assert "  0%" in t.screen() and t.model.plays == 1


def test_effects_switch_and_reveal_plays(open_page, clock):
    t = open_page(effects.PAGE, (80, 20))
    later(t, clock, 5)
    assert "ACCESS GRANTED" in t.screen()
    t.press("right")
    assert t.model.section == 1 and "Rain(content=card)" in t.screen()
    before = t.screen()
    later(t, clock, 0.5)
    assert t.screen() != before


def test_logo_options_and_on_done(open_page, clock):
    t = open_page(logo.PAGE)
    later(t, clock, 8, 40)
    assert t.model.shown == 1 and "your own splash screen" in t.screen()
    t.press("down")  # the small font
    assert t.model.font == "small" and t.model.plays == 1
    t.press("tab", " ")
    assert not t.model.subtitle


def test_logo_draws_whole_without_an_app():
    text = render_to_string(logo.PAGE.view(logo.PAGE.state), 100, 30)
    assert "your own splash screen" in text


def test_bigtext_follows_the_text_and_the_look(open_page):
    t = open_page(bigtext.PAGE)
    before = t.screen()
    t.type("7")
    assert t.model.text.value == "12:457" and t.screen() != before
    t.press("tab", "down", "down")
    assert t.model.look == "gradient"


def test_widgets_calendar_picks_a_day(open_page):
    t = open_page(widgets.PAGE)
    t.press("right", "enter")
    assert t.model.picked == f"{t.model.day.value:%Y-%m-%d}" and t.model.picked in t.screen()
    t.tick()
    assert t.model.t == 1


def test_chart_options_page_draws_every_variation(open_page):
    screen = open_page(options.PAGE).screen()
    assert screen.count("■") >= 2 * options.WEEKS * 7  # the two heatmaps
    assert "labels=False" in screen and "legend=False" in screen
    assert "█" in screen and "▀" in screen  # the half-block canvas
    assert "•" in screen  # the char canvas
    assert screen.count("└┬") == 2  # two plots, each with its x axis


def test_chart_options_zoomed_plot_keeps_its_limits(open_page):
    screen = open_page(options.PAGE).screen()
    axis = next(line for line in screen.splitlines() if " 3  " in line and " 4  " in line)
    zoomed = axis.split("│ │")[1]
    assert zoomed.split() == ["2", "3", "4", "5", "6", "│"]  # xlim=(2, 6); the plot beside it starts at 0
    assert "━ sin" in screen and screen.count("━ sin") == 1  # legend=False on the zoomed one


def test_effect_variants_play_again_on_enter(open_page):
    t = open_page(variants.PAGE)
    screen = t.screen()
    assert all(name in screen for name in ("Rain", "Snow", "Fireworks", "Logo", "Reveal", "Shimmer"))
    assert "a shimmer in other colors" in screen and variants.WORDS not in screen  # the reveal has just started
    t.press("enter")
    assert t.model.plays == 1


def test_diagrams_built_in_code_are_drawn_by_their_own_views(open_page):
    t = open_page(diagrams.PAGE)
    t.press("right", "right")  # the third tab: a Graph built in code, drawn by GraphView
    assert diagrams.NAMES[t.model.sample] == "Graph()" and "Review" in t.screen() and "GraphNode(" in t.screen()
    t.press("tab", "right", "enter")  # into the drawing: the next node, picked
    assert t.model.selected == "review"
    t.press("f2")  # the fourth: a Sequence, drawn by SequenceView
    assert diagrams.NAMES[t.model.sample] == "Sequence()" and "runs in a thread" in t.screen()
    assert t.model.selected is None
    t.press("f2")
    assert t.model.sample == 0 and "Ready?" in t.screen()  # and around to the first


def test_nodes_each_kind_of_change_has_its_own_callback(open_page):
    t = open_page(nodes.PAGE, (100, 30))
    t.press("tab", "right")
    assert t.model.event == "on_move: read"
    t.press("delete")
    assert t.model.event == "on_remove: read" and t.model.status.startswith("removed")
