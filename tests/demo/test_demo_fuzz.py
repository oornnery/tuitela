"""Random keys and mouse events on every demo page: no input may crash the app."""

import random

import pytest

from tuitela import App, Click, Key, MouseMove, Paste, Release, Scroll, demo
from tuitela.testing import Tester

SIZE = (120, 36)
STEPS = 80
KEYS = ("up", "down", "left", "right", "enter", " ", "tab", "shift+tab", "a", "x", "1", "backspace", "pgdn", "pgup",
        "home", "end", "ctrl+a", "ctrl+z", "f2", "d", "p", "c", "r", "m", "b", "n", "t", "delete", "ctrl+left")


def random_message(rng: random.Random, t: Tester):
    if rng.random() < 0.5:
        return Key(rng.choice(KEYS))
    x, y = rng.randrange(SIZE[0]), rng.randrange(SIZE[1])
    regions = t.app._last.regions
    if regions and rng.random() < 0.8:  # mostly aim at something clickable
        rect = rng.choice(regions)[1]
        x, y = rect.x, rect.y
    return rng.choice((Click(x, y), Release(x, y), MouseMove(x, y), MouseMove(x, y, "left"),
                       Scroll(x, y, rng.choice((-1, 1))), Paste("abc")))


@pytest.mark.parametrize("section", range(len(demo.PAGES)), ids=[p.name for p in demo.PAGES])
def test_page_survives_random_input(section: int):
    rng = random.Random(section)
    t = Tester(App(demo.Demo(), demo.update, demo.view, subscriptions=demo.subscriptions), SIZE)
    t.app.model = demo.Demo().go(section, "page")
    t.send(demo.app.Tick())
    for _ in range(STEPS):
        if t.dialog is not None and rng.random() < 0.3:
            t.press("esc")
            continue
        t.send(random_message(rng, t))
        if not t.running:
            return
        if t.model.section != section:  # a click on the sidebar left the page: come back
            t.app.model = t.model.go(section, "page")
