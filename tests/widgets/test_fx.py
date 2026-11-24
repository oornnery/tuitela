"""Frame effects: deterministic, animated, clipped to their area and safe at tiny sizes."""

import pytest

from tuitela import App, Panel, Text, center, layers, render, render_to_string
from tuitela.demo.page import Ctx, Tick
from tuitela.demo.pages.visual.effects import PAGE
from tuitela.render.buffer import Buffer
from tuitela.render.geometry import Rect
from tuitela.testing import Tester
from tuitela.widgets.fx import Fireworks, Rain, Reveal, Snow, noise, unit

BACKGROUNDS = (Rain, Snow, Fireworks)
FRAME = 40  # a frame where every effect has something on screen


def test_noise_is_deterministic_and_spread():
    assert noise(1, 2, 3) == noise(1, 2, 3) and noise(1, 2, 3) != noise(1, 2, 4)
    values = [unit(i) for i in range(1000)]
    assert all(0 <= v < 1 for v in values) and 0.4 < sum(values) / len(values) < 0.6


@pytest.mark.parametrize("effect", BACKGROUNDS)
def test_background_is_deterministic_and_changes_with_the_frame(effect):
    first = render_to_string(effect(FRAME), 50, 14)
    assert first.strip() and first == render_to_string(effect(FRAME), 50, 14)
    assert first != render_to_string(effect(FRAME + 3), 50, 14)
    assert first != render_to_string(effect(FRAME, seed=9), 50, 14)


@pytest.mark.parametrize("effect", BACKGROUNDS)
def test_background_draws_only_inside_its_rect(effect):
    buf = Buffer(30, 20)
    inside = Rect(5, 4, 12, 7)
    for frame in range(0, 80, 7):
        effect(frame, density=1.0).render(buf, inside)
    for y in range(buf.h):
        for x in range(buf.w):
            if not (inside.x <= x < inside.x + inside.w and inside.y <= y < inside.y + inside.h):
                assert buf.chars[y * buf.w + x] == " ", (x, y)


@pytest.mark.parametrize("effect", BACKGROUNDS)
@pytest.mark.parametrize("size", [(0, 0), (1, 1), (0, 5), (5, 0), (1, 6), (6, 1), (2, 2)])
def test_background_survives_tiny_sizes(effect, size):
    for frame in range(0, 60, 5):
        render(effect(frame, density=1.0), *size)


def test_content_on_top_stays_readable():
    card = center(Text("HELLO WORLD"))
    for effect in BACKGROUNDS:
        assert "HELLO WORLD" in render_to_string(effect(FRAME, density=1.0, content=card), 40, 9)
        assert "HELLO WORLD" in render_to_string(layers(effect(FRAME, density=1.0), card), 40, 9)
    boxed = render_to_string(Snow(FRAME, density=1.0, content=Panel(Text("inside"), style="on $surface")), 20, 3)
    assert boxed.splitlines()[1] == "│ inside           │"  # an opaque panel hides the effect behind it


def test_content_sets_the_size():
    assert Rain(0, content=Text("abc")).measure(40) == (3, 1)
    assert Rain(0).measure(40) == (40, 0)  # alone, it fills what its parent gives it (grow or height)


def test_density_is_validated():
    with pytest.raises(ValueError):
        Snow(0, density=1.5)


def test_typewriter_reveals_letters_and_hides_the_cursor_at_the_end():
    assert render_to_string(Reveal("Hello", 0), 20, 1) == "▌"
    assert render_to_string(Reveal("Hello", 3), 20, 1) == "Hel▌"
    assert render_to_string(Reveal("Hello", 6, speed=2), 20, 1) == "Hel▌"
    assert render_to_string(Reveal("Hello", 99), 20, 1) == "Hello" and Reveal("Hello", 99).done
    assert Reveal("Hello", 0).measure(20) == (6, 1)  # the full text: the layout does not move


def test_decode_scrambles_then_settles():
    early = render_to_string(Reveal("ACCESS GRANTED", 5, decode=True), 20, 1)
    assert early != "ACCESS GRANTED" and early == render_to_string(Reveal("ACCESS GRANTED", 5, decode=True), 20, 1)
    final = Reveal("ACCESS GRANTED", 60, decode=True)
    assert final.done and render_to_string(final, 20, 1) == "ACCESS GRANTED"
    assert render_to_string(Reveal("", 3, decode=True), 5, 1) == ""


def test_reveal_rejects_a_bad_speed():
    with pytest.raises(ValueError):
        Reveal("x", 0, speed=0)


def test_demo_page_switches_effects_and_animates():
    t = Tester(App(PAGE.state, PAGE.update, lambda s: PAGE.view(s, Ctx(s.frame, True))), (80, 20))
    for _ in range(40):
        t.send(Tick())
    assert "ACCESS GRANTED" in t.screen()
    t.press("tab")
    assert t.model.section == 1 and "Rain(frame)" in t.screen()
    before = t.screen()
    t.send(Tick()).send(Tick())
    assert t.screen() != before
    t.click(("effect", 3))
    assert "Fireworks(frame)" in t.screen()
