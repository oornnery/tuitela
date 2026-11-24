"""Logo: pixel letters, the reveal, the subtitle, the scale that fits and the rain behind."""

import pytest

from tuitela import Logo, render, render_to_string
from tuitela.render.font import SMALL, grid
from tuitela.render.node import RenderContext
from tuitela.widgets.effects.logo import LOGO_FPS, REVEAL

START = 1000.0  # an App clock reading


def ink(text: str) -> int:
    return sum(text.count(ch) for ch in "█▀▄")


def at(logo: Logo, frame: int, w: int, h: int) -> str:
    """The logo at animation `frame` on the App's clock (it starts on the first frame drawn)."""
    views: dict = {}
    render(logo, w, h, ctx=RenderContext({}, None, views=views, now=START))
    buf = render(logo, w, h, ctx=RenderContext({}, None, views=views, now=START + (frame + 0.5) / LOGO_FPS))
    return "\n".join(buf.lines())


def test_logo_reveals_pixel_by_pixel_and_draws_whole_without_an_app():
    whole = render_to_string(Logo("tuitela"), 60, 6)
    assert ink(at(Logo("tuitela"), 0, 60, 6)) < ink(at(Logo("tuitela"), REVEAL // 2, 60, 6))
    assert ink(at(Logo("tuitela"), REVEAL, 60, 6)) == ink(whole) > 0


def test_logo_picks_the_largest_scale_that_fits_and_letters_get_colors():
    assert len(grid("ab", scale=2)[0]) == 2 * len(grid("ab")[0])
    assert len(grid("ab", SMALL)[0]) < len(grid("ab")[0])  # the small font is narrower
    wide, narrow = Logo("tuitela").measure(200), Logo("tuitela").measure(50)
    assert wide[0] > narrow[0] and narrow[0] <= 50
    buf = render(Logo("ab", colors=("$success", "$error")), 30, 3)
    assert len({buf.styles[i] for i, ch in enumerate(buf.chars) if ch in "█▀▄"}) >= 2


def test_logo_subtitle_decodes_and_finish_tells_when_the_animation_ends():
    assert "ready" in render_to_string(Logo("ok", subtitle="ready"), 40, 14)
    assert "ready" not in at(Logo("ok", subtitle="ready"), 0, 40, 14)
    assert 5 < Logo.finish("ready") < 100
    assert "?" not in render_to_string(Logo("é#"), 30, 4)  # unknown characters are spaces, never a crash


def test_logo_rain_fills_the_area_and_bad_options_raise():
    assert len(at(Logo("a", rain=True), 10, 30, 8).replace(" ", "").replace("\n", "")) > ink("")
    with pytest.raises(ValueError, match="color"):
        Logo("a", colors=())
    with pytest.raises(ValueError, match="scale"):
        Logo("a", scale=0)
