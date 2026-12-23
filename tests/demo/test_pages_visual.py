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


def test_charts_l_cycles_the_progress_look_and_k_the_spinner_kind(open_page):
    t = open_page(charts.PAGE)
    assert 'look="line"' in t.screen() and 'kind="dots"' in t.screen()
    t.press("l")
    assert t.model.look == "segments" and "▌▌▌" in t.screen()
    t.press("k", "k")
    assert t.model.spinner == "arc" and 'kind="arc"' in t.screen()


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


def test_animations_e_changes_the_easing_and_plays_it_again(open_page, clock):
    t = open_page(animations.PAGE)
    later(t, clock, 2)
    assert "100%" in t.screen()
    t.press("e")
    later(t, clock, 0.01, 1)
    assert t.model.ease == "in_out" and 'ease="in_out"' in t.screen() and "  0%" in t.screen()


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


def test_chart_options_page_draws_one_of_each_chart(open_page):
    screen = open_page(options.PAGE).screen()
    assert screen.count("■") >= options.WEEKS * 7  # the heatmap
    assert "labels=True" in screen and "the defaults" in screen and 'mode="braille"' in screen
    assert screen.count("└┬") == 1 and "━ sin" in screen  # one plot, with its x axis and its legend


def test_chart_options_keys_switch_each_option_live(open_page):
    t = open_page(options.PAGE)
    t.press("h", "a")
    assert '"$primary")  (h)' in t.screen() and "labels=False" in t.screen()
    t.press("m")
    assert t.model.mode == "block" and "█" in t.screen() and "▀" in t.screen()  # half blocks
    t.press("m")
    assert t.model.mode == "char" and "•" in t.screen()


def test_chart_options_z_zooms_the_plot_to_its_limits(open_page):
    t = open_page(options.PAGE)
    t.press("z")
    screen = t.screen()
    axis = next(line for line in screen.splitlines() if "2.0" in line and "6.0" in line)
    assert axis.split()[1] == "2.0" and axis.split()[-2] == "6.0"  # xlim=(2, 6)
    assert "legend=False" in screen and "━ sin" not in screen


def test_effect_variants_play_again_on_enter(open_page):
    t = open_page(variants.PAGE)
    screen = t.screen()
    assert all(name in screen for name in ("Rain", "Logo", "Reveal", "Shimmer"))
    assert "a shimmer in other colors" in screen and variants.WORDS not in screen  # the reveal has just started
    t.press("enter")
    assert t.model.plays == 1


def test_effect_variants_keys_switch_the_effect_its_color_and_density(open_page):
    t = open_page(variants.PAGE)
    assert 'Rain(color="$primary", density=1.0)' in t.screen()
    t.press("e", "c", "d")
    assert 'Snow(color="$secondary", density=0.3)' in t.screen()
    t.press("e")
    assert "Fireworks(density=0.3)" in t.screen()  # bursts in every theme color: no color=


def test_diagrams_built_in_code_are_drawn_by_their_own_views(open_page):
    t = open_page(diagrams.PAGE)
    t.press("right", "right")  # the third tab: a Graph built in code, drawn by GraphView
    assert diagrams.NAMES[t.model.sample] == "Graph()" and "Review" in t.screen() and "GraphNode(" in t.screen()
    t.press("tab", "right", "enter")  # into the drawing: the next node, picked
    assert t.model.selected == "review"
    t.press("f2")  # the fourth: a Sequence, drawn by SequenceView
    assert diagrams.NAMES[t.model.sample] == "Sequence()" and "runs in a thread" in t.screen()
    assert t.model.selected is None
    t.press("f2", "f2")
    assert t.model.sample == 0 and "Ready?" in t.screen()  # and around to the first


def test_every_step_of_the_ladder_opens_its_message(open_page):
    t = open_page(diagrams.PAGE)
    t.press("f2", "f2", "f2", "f2")
    assert t.model.ladder and "═▶" in t.screen() and "DTMF 5" in t.screen()
    t.click(text="DTMF 5")
    assert t.model.step == 7 and "INFO sip:bob@10.0.0.3" in t.screen() and "Signal=5" in t.screen()
    assert len(t.model.messages) == len(t.model.calls.steps)
    for step in range(6, -1, -1):  # each message whole in its panel
        t.press("up")
        assert t.model.step == step
        assert all(line in t.screen() for line in t.model.messages[step].splitlines())
        assert all(address in t.screen().splitlines()[5] for address in ("10.0.0.1", "10.0.0.2", "10.0.0.3"))


def test_the_ladder_shows_the_sdp_of_the_messages(open_page):
    t = open_page(diagrams.PAGE)
    t.press("f2", "f2", "f2", "f2")
    seen = []
    for _ in diagrams.MEDIA:
        lines = t.screen().splitlines()
        first = next(i for i, line in enumerate(lines) if "+2.314 " in line)
        seen.append(lines[first - 1])  # the row above it: under the 200 OK of Bob
        t.press("d")
    assert "200 OK" in seen[0] and " 10.0.0.3:4000 " in seen[1] and " PCMU " in seen[2]
    assert " 10.0.0.3:4000 PCMU " in seen[3]
    assert t.model.media == 0 and "100 Trying ┄" in t.screen()
    assert diagrams.media_text(diagrams.MESSAGES[3], 3) == "10.0.0.3:4000 PCMU"


def test_the_ladder_follows_the_digits_it_sends(open_page):
    t = open_page(diagrams.PAGE)
    t.press("f2", "f2", "f2", "f2", "tab", "up", "m", "m")  # on the last step: the mark goes along
    assert t.model.step == len(t.model.calls.steps) - 1 == 12
    assert "+11.008" in t.screen() and "CSeq: 4 INFO" in t.screen()
    t.press("up")
    assert "Signal=2" in t.screen()
    t.press("f2")
    assert t.model.step is None


def test_the_message_goes_to_the_other_side_of_the_ladder(open_page):
    t = open_page(diagrams.PAGE)
    t.press("f2", "f2", "f2", "f2", "tab", "up")
    title = next(line for line in t.screen().splitlines() if "SequenceView" in line)
    assert title.index("message") < title.index("SequenceView")
    t.press("s", "up")  # the ladder keeps the focus
    title = next(line for line in t.screen().splitlines() if "SequenceView" in line)
    assert title.index("message") > title.index("SequenceView")
    assert t.model.step == 7 and "Signal=5" in t.screen()


def test_nodes_each_kind_of_change_has_its_own_callback(open_page):
    t = open_page(nodes.PAGE, (100, 30))
    t.press("tab", "right")
    assert t.model.event == "on_move: read"
    t.press("delete")
    assert t.model.event == "on_remove: read" and t.model.status.startswith("removed")
