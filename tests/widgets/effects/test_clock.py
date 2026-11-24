"""Effects on the App's clock: Reveal, Logo, Rain, Snow, Fireworks, Shimmer and Tween need no frame counter."""

import time

from tuitela import App, Model, Text, col
from tuitela.render.anim import Tween, elapsed, linear
from tuitela.render.node import RenderContext, render, render_to_string
from tuitela.testing import Tester
from tuitela.widgets.effects.ambient import AMBIENT_FPS, Fireworks, Rain, Snow
from tuitela.widgets.effects.logo import LOGO_FPS, Logo
from tuitela.widgets.effects.reveal import REVEAL_FPS, Reveal
from tuitela.widgets.feedback.bigtext import Shimmer

START = 1000.0  # an App clock reading (never 0: 0 means a still frame)


class Clock:
    """Frames drawn like the App draws them: one RenderContext per frame, sharing the kept view state."""

    def __init__(self) -> None:
        self.views: dict = {}

    def draw(self, node, now: float, size=(40, 3)):
        ctx = RenderContext({}, None, views=self.views, now=now)
        return render(node, *size, ctx=ctx), ctx


def lines(buf) -> str:
    return "\n".join(buf.lines()).rstrip()


def finished(m):
    return m + 1


def test_reveal_plays_on_the_clock_from_its_first_frame_and_stops_asking_for_frames():
    clock = Clock()
    first, _ = clock.draw(Reveal("Hello"), START)
    assert "Hello" not in lines(first) and first.refresh == 1 / REVEAL_FPS
    half, _ = clock.draw(Reveal("Hello"), START + 2.5 / REVEAL_FPS)
    assert lines(half).startswith("He") and "Hello" not in lines(half)
    whole, ctx = clock.draw(Reveal("Hello", on_done=finished), START + 1)
    assert lines(whole) == "Hello" and whole.refresh is None
    assert ctx.calls == [(finished, ctx.calls[0][1])]
    again, ctx = clock.draw(Reveal("Hello", on_done=finished), START + 2)
    assert lines(again) == "Hello" and ctx.calls == []  # on_done once per showing


def test_reveal_plays_again_after_it_was_hidden_and_is_whole_without_an_app():
    clock = Clock()
    clock.draw(Reveal("Hello"), START)
    clock.draw(Reveal("Hello"), START + 1)
    clock.draw(Text("another page"), START + 2)
    back, _ = clock.draw(Reveal("Hello"), START + 3)
    assert "Hello" not in lines(back) and back.refresh is not None
    assert render_to_string(Reveal("Hello"), 20, 1) == "Hello"
    assert render(Reveal("Hello"), 20, 1).refresh is None


def test_reveal_decode_settles_on_the_clock():
    clock = Clock()
    scrambled, _ = clock.draw(Reveal("ACCESS", decode=True), START)
    late = START + Reveal("ACCESS", decode=True).length / REVEAL_FPS
    settled, _ = clock.draw(Reveal("ACCESS", decode=True), late)
    assert lines(scrambled) != "ACCESS" and lines(settled) == "ACCESS" and settled.refresh is None


def test_a_screen_below_another_has_no_clock_and_draws_a_still_frame():
    buf = render(Reveal("Hello"), 20, 1, ctx=RenderContext({}, None))
    assert buf.refresh is None and "\n".join(buf.lines()).strip() == "Hello"
    assert elapsed(buf, "x") is None


def test_ambient_effects_move_with_the_clock_and_rest_at_density_zero():
    clock = Clock()
    for effect in (Rain, Snow, Fireworks):
        a, _ = clock.draw(effect(), START, (30, 10))
        b, _ = clock.draw(effect(), START + 3, (30, 10))
        assert a.refresh == 1 / AMBIENT_FPS and lines(a) != lines(b), effect.__name__
        idle, _ = clock.draw(effect(density=0), START, (30, 10))
        assert idle.refresh is None and lines(idle) == ""


def test_shimmer_sweeps_by_itself():
    clock = Clock()
    a, _ = clock.draw(Shimmer("loading"), START)
    b, _ = clock.draw(Shimmer("loading"), START + 0.25)
    assert a.refresh is not None and a.styles[:7] != b.styles[:7]
    assert render(Shimmer("loading"), 10, 1).refresh is None


def test_logo_plays_then_waits_hold_seconds_and_calls_on_done_once():
    clock = Clock()
    end = Logo.finish("ready") / LOGO_FPS
    logo = Logo("ok", subtitle="ready", hold=1.0, on_done=finished)
    first, ctx = clock.draw(logo, START, (40, 14))
    assert first.refresh == 1 / LOGO_FPS and ctx.calls == [] and "ready" not in lines(first)
    whole, ctx = clock.draw(logo, START + end + 0.5, (40, 14))
    assert "ready" in lines(whole) and ctx.calls == [] and whole.refresh is not None  # waits for the hold
    done, ctx = clock.draw(logo, START + end + 1.1, (40, 14))
    assert [fn for fn, _ in ctx.calls] == [finished] and done.refresh is None
    _, ctx = clock.draw(logo, START + end + 2, (40, 14))
    assert ctx.calls == []


class Splash(Model):
    splash: bool = True


def enter(m: Splash) -> Splash:
    return m.set(splash=False)


def splash_view(m: Splash):
    return Logo("hi", subtitle="go", on_done=enter) if m.splash else col(Text("main screen"))


def test_a_splash_screen_moves_on_with_no_frame_counter_in_its_model(monkeypatch):
    now = [START]

    def fake_clock() -> float:
        return now[0]

    monkeypatch.setattr(time, "monotonic", fake_clock)
    t = Tester(App(Splash(), splash_view), (40, 14))
    assert t.model.splash
    now[0] += Logo.finish("go") / LOGO_FPS + 0.1
    t.resize(40, 14)  # the redraw the Logo asked for; the Tester runs the on_done it reported
    assert not t.model.splash and "main screen" in t.screen()


def test_tween_started_in_update_is_read_on_the_clock(monkeypatch):
    now = [START]

    def fake_clock() -> float:
        return now[0]

    monkeypatch.setattr(time, "monotonic", fake_clock)
    t = Tween(0.0, 10.0, frames=30, ease=linear).started()
    clock = Clock()
    probe = Text("")
    buf, _ = clock.draw(probe, START + 0.5)
    assert t.at(buf) == 5.0 and buf.refresh is not None
    late, _ = clock.draw(probe, START + 2)
    assert t.at(late) == 10.0 and late.refresh is None
    assert t.at(render(probe, 1, 1)) == 10.0  # without an App: the end value
