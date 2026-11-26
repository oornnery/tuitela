"""Timer / TimerState on the App's clock, and BigText drawn from the shared SMALL font."""

import time

import pytest

from tuitela import App, BigText, Col, Model, Update, render_to_string
from tuitela.render.node import RenderContext, render
from tuitela.testing import Tester
from tuitela.widgets.feedback.timers import TIMER_REFRESH, Timer, TimerState

START = 500.0


def test_timer_state_counts_on_the_clock_with_no_ticks():
    t = TimerState(60).start(now=START)
    assert t.running and t.left(START + 10) == 50 and t.ratio(START + 15) == 0.25
    paused = t.pause(now=START + 20)
    assert not paused.running and paused.left(START + 999) == 40  # paused: time does not count
    again = paused.start(now=START + 100)
    assert again.left(START + 130) == 10 and again.finished(START + 140) and again.left(START + 200) == 0
    assert again.finished(START + 140) and again.start(now=START + 150) == again  # a finished one stays put
    assert again.reset() == TimerState(60)
    watch = TimerState().toggle(now=START)
    assert watch.elapsed(START + 3600.5) == 3600.5 and watch.left(START + 9) == 0
    with pytest.raises(ValueError, match="negative"):
        TimerState(-1)


def draw(node, now):
    return render(node, 20, 5, ctx=RenderContext({}, None, now=now))


def test_timer_shows_the_time_and_asks_for_redraws_only_while_it_runs():
    running = TimerState(90).start(now=START)
    buf = draw(Timer(running), START + 0.5)
    assert buf.lines()[0].strip() == "01:30" and buf.refresh == TIMER_REFRESH  # a countdown rounds up
    assert draw(Timer(running), START + 31).lines()[0].strip() == "00:59"
    paused = running.pause(now=START + 31)
    still = draw(Timer(paused), START + 50)
    assert still.lines()[0].strip() == "00:59" and still.refresh is None
    watch = TimerState().start(now=START)
    assert draw(Timer(watch), START + 61.9).lines()[0].strip() == "01:01"  # a stopwatch rounds down
    big = draw(Timer(running, big=True), START + 1)
    assert big.refresh == TIMER_REFRESH and "█" in "\n".join(big.lines())
    with pytest.raises(TypeError, match="TimerState"):
        Timer(60)  # ty: ignore[invalid-argument-type]


def test_timer_shows_whole_seconds_through_the_clock_rounding():
    # (62.01 + 2) - 62.01 is 1.99999999999999: just below a power of two the float clock loses digits (CI runners
    # read about 60 s on the monotonic clock) and the countdown, rounded up, showed one second more
    since = 62.01
    countdown, watch = TimerState(10).start(now=since), TimerState().start(now=since)
    assert Timer(countdown).text(now=since + 2) == "00:08"
    assert Timer(watch).text(now=since + 2) == "00:02"


class Kitchen(Model):
    egg: TimerState = TimerState(180)
    rings: int = 0


def ring(m: Kitchen) -> Kitchen:
    return m.set(rings=m.rings + 1, egg=m.egg.reset())


def kitchen_view(m: Kitchen):
    return Col(Timer(m.egg, on_done=ring))


update = Update()


@update.key("s", help="start")
def start(m: Kitchen) -> Kitchen:
    return m.set(egg=m.egg.toggle())


def test_a_countdown_calls_on_done_once_with_no_every_timer(monkeypatch):
    now = [START]

    def fake_clock() -> float:
        return now[0]

    monkeypatch.setattr(time, "monotonic", fake_clock)
    t = Tester(App(Kitchen(), update, kitchen_view), (20, 3)).press("s")
    assert t.model.egg.running and "03:00" in t.screen()
    now[0] += 60
    t.resize(20, 3)  # the redraw the Timer asked for
    assert "02:00" in t.screen() and t.app._queue.empty()
    now[0] += 200
    t.resize(20, 3)  # the Tester runs the on_done the frame reported
    assert t.model.rings == 1 and not t.model.egg.running and "03:00" in t.screen()


def test_bigtext_uses_the_shared_small_font_with_the_same_output():
    expected = (" █  ███     ███ ███     ███ █ █     █ █\n"
                "██    █  █  █ █ █       █ █ ██        █\n"
                " █  ███     █ █ ███     █ █ █   ███  █\n"
                " █  █    █  █ █   █     █ █ ██      █\n"
                "███ ███     ███ ███     ███ █ █     █ █")
    assert render_to_string(BigText("12:05 ok-%é"), 60, 5) == expected
