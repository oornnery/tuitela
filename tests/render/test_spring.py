"""Spring: a value that follows its target with spring physics, on the App's clock or stepped by hand."""

import time

import pytest

from tuitela.render.anim import Spring
from tuitela.render.node import RenderContext, Text, render

START = 1000.0  # an App clock reading (never 0: 0 means a still frame)
DT = 1 / 60


def settle(spring: Spring, seconds: float) -> Spring:
    for _ in range(round(seconds / DT)):
        spring = spring.step(DT)
    return spring


def test_a_spring_reaches_its_target_and_rests():
    spring = settle(Spring(0.0, target=10.0), 2)
    assert spring.value == pytest.approx(10.0, abs=0.01) and spring.done


def test_a_bouncy_spring_overshoots_and_a_stiff_damped_one_does_not():
    bouncy, damped = Spring(0.0, target=10.0, damping=8), Spring(0.0, target=10.0, damping=60)
    peak_bouncy = peak_damped = 0.0
    for _ in range(120):
        bouncy, damped = bouncy.step(DT), damped.step(DT)
        peak_bouncy, peak_damped = max(peak_bouncy, bouncy.value), max(peak_damped, damped.value)
    assert peak_bouncy > 10.5
    assert peak_damped <= 10.0


def test_one_big_step_lands_where_many_small_ones_do():
    spring = Spring(0.0, target=5.0, damping=12)
    one = spring.step(0.3)
    many = settle(spring, 0.3)
    assert one.value == pytest.approx(many.value, abs=1e-6)
    assert one.velocity == pytest.approx(many.velocity, abs=1e-6)


def test_retargeting_keeps_the_velocity():
    moving = Spring(0.0, target=10.0).step(0.1)
    turned = moving.to(-10.0, now=moving.start)
    assert turned.velocity == moving.velocity and turned.value == moving.value and turned.target == -10.0


def fixed_clock() -> float:
    return START


def test_a_spring_is_read_on_the_app_clock(monkeypatch):
    monkeypatch.setattr(time, "monotonic", fixed_clock)
    spring = Spring(0.0).to(10.0)
    probe = Text("")
    views: dict = {}
    early = render(probe, 1, 1, ctx=RenderContext({}, views=views, now=START + 0.1))
    value = spring.at(early)
    assert 0 < value < 10 and early.refresh is not None
    assert value == pytest.approx(spring.step(0.1).value)
    late = render(probe, 1, 1, ctx=RenderContext({}, views=views, now=START + 5))
    assert spring.at(late) == 10.0 and late.refresh is None
    assert spring.at(render(probe, 1, 1)) == 10.0  # without an App: the target


def test_a_spring_needs_a_positive_stiffness():
    with pytest.raises(ValueError, match="stiffness"):
        Spring(stiffness=0)
