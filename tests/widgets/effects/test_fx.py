"""Frame effects: deterministic, animated, clipped to their area and safe at tiny sizes."""

import pytest

from tuitela import Panel, Text, center, layers, render, render_to_string
from tuitela.render.buffer import Buffer
from tuitela.render.geometry import Rect
from tuitela.render.node import RenderContext
from tuitela.widgets.effects.ambient import AMBIENT_FPS, Fireworks, Rain, Snow, noise, unit
from tuitela.widgets.effects.reveal import Reveal

BACKGROUNDS = (Rain, Snow, Fireworks)
FRAME = 40  # a frame where every effect has something on screen


def at(node, frame: int, w: int, h: int, buf: Buffer | None = None, rect: Rect | None = None):
    """Draw `node` on the App's clock at animation `frame` (into `buf` at `rect` when given)."""
    ctx = RenderContext({}, None, now=(frame + 0.5) / AMBIENT_FPS)
    if buf is None:
        return "\n".join(render(node, w, h, ctx=ctx).lines()).rstrip("\n")
    buf.ctx = ctx
    node.render(buf, rect)
    return None


def test_noise_is_deterministic_and_spread():
    assert noise(1, 2, 3) == noise(1, 2, 3) and noise(1, 2, 3) != noise(1, 2, 4)
    values = [unit(i) for i in range(1000)]
    assert all(0 <= v < 1 for v in values) and 0.4 < sum(values) / len(values) < 0.6


@pytest.mark.parametrize("effect", BACKGROUNDS)
def test_background_is_deterministic_and_changes_with_the_frame(effect):
    first = at(effect(), FRAME, 50, 14)
    assert first.strip() and first == at(effect(), FRAME, 50, 14)
    assert first != at(effect(), FRAME + 3, 50, 14)
    assert first != at(effect(seed=9), FRAME, 50, 14)


@pytest.mark.parametrize("effect", BACKGROUNDS)
def test_background_draws_only_inside_its_rect(effect):
    buf = Buffer(30, 20)
    inside = Rect(5, 4, 12, 7)
    for frame in range(0, 80, 7):
        at(effect(density=1.0), frame, 0, 0, buf, inside)
    for y in range(buf.h):
        for x in range(buf.w):
            if not (inside.x <= x < inside.x + inside.w and inside.y <= y < inside.y + inside.h):
                assert buf.chars[y * buf.w + x] == " ", (x, y)


@pytest.mark.parametrize("effect", BACKGROUNDS)
@pytest.mark.parametrize("size", [(0, 0), (1, 1), (0, 5), (5, 0), (1, 6), (6, 1), (2, 2)])
def test_background_survives_tiny_sizes(effect, size):
    for frame in range(0, 60, 5):
        at(effect(density=1.0), frame, *size)


def test_content_on_top_stays_readable():
    card = center(Text("HELLO WORLD"))
    for effect in BACKGROUNDS:
        assert "HELLO WORLD" in at(effect(density=1.0, content=card), FRAME, 40, 9)
        assert "HELLO WORLD" in at(layers(effect(density=1.0), card), FRAME, 40, 9)
    boxed = at(Snow(density=1.0, content=Panel(Text("inside"), style="on $surface")), FRAME, 20, 3)
    assert boxed.splitlines()[1] == "│ inside           │"  # an opaque panel hides the effect behind it


def test_content_sets_the_size():
    assert Rain(content=Text("abc")).measure(40) == (3, 1)
    assert Rain().measure(40) == (40, 0)  # alone, it fills what its parent gives it (grow or height)


def test_density_is_validated():
    with pytest.raises(ValueError):
        Snow(density=1.5)


def test_typewriter_reveals_letters_and_hides_the_cursor_at_the_end():
    assert render_to_string(Reveal("Hello").at(0), 20, 1) == "▌"
    assert render_to_string(Reveal("Hello").at(3), 20, 1) == "Hel▌"
    assert render_to_string(Reveal("Hello", speed=2).at(6), 20, 1) == "Hel▌"
    assert render_to_string(Reveal("Hello").at(99), 20, 1) == "Hello"
    assert Reveal("Hello").measure(20) == (6, 1)  # the full text: the layout does not move


def test_decode_scrambles_then_settles():
    early = render_to_string(Reveal("ACCESS GRANTED", decode=True).at(5), 20, 1)
    assert early != "ACCESS GRANTED" and early == render_to_string(Reveal("ACCESS GRANTED", decode=True).at(5), 20, 1)
    assert render_to_string(Reveal("ACCESS GRANTED", decode=True).at(60), 20, 1) == "ACCESS GRANTED"
    assert render_to_string(Reveal("", decode=True).at(3), 5, 1) == ""


def test_reveal_rejects_a_bad_speed():
    with pytest.raises(ValueError):
        Reveal("x", speed=0)


