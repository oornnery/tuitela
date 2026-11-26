"""Random keys and mouse events on every demo page, through the shell and run on its own: no input may crash it."""

import importlib
import pkgutil
import random

import pytest

from tuitela import App, AppKeys, Click, Key, MouseMove, Paste, Release, Scroll, demo
from tuitela.testing import Tester

SIZE = (120, 36)
STEPS = 80
KEYS = ("up", "down", "left", "right", "enter", " ", "tab", "shift+tab", "a", "x", "1", "backspace", "pgdn", "pgup",
        "home", "end", "ctrl+a", "ctrl+z", "f2", "d", "p", "c", "r", "m", "b", "n", "t", "delete")
SHELL_KEYS = (*KEYS, "ctrl+left")
PAGE_KEYS = (*KEYS, "esc", "ctrl+v")
GROUPS = ("input", "data", "visual")  # the pages run on their own
PAGES = [importlib.import_module(f"tuitela.demo.pages.{group}.{m.name}").PAGE for group in GROUPS
         for m in pkgutil.iter_modules(importlib.import_module(f"tuitela.demo.pages.{group}").__path__)]


def random_message(rng: random.Random, regions: list, keys: tuple[str, ...]):
    if rng.random() < 0.5:
        return Key(rng.choice(keys))
    x, y = rng.randrange(SIZE[0]), rng.randrange(SIZE[1])
    if regions and rng.random() < 0.8:  # mostly aim at something clickable
        rect = rng.choice(regions)[1]
        x, y = rect.x, rect.y
    return rng.choice((Click(x, y), Release(x, y), MouseMove(x, y), MouseMove(x, y, "left"),
                       Scroll(x, y, rng.choice((-1, 1))), Paste("abc")))


@pytest.mark.parametrize("section", range(len(demo.PAGES)), ids=[p.name for p in demo.PAGES])
def test_page_in_the_shell_survives_random_input(section: int):
    rng = random.Random(section)
    t = Tester(App(demo.Demo().go(section), demo.update, demo.view, keys=AppKeys(quit=())), SIZE)
    t.press(demo.app.FOCUS_KEY).tick()
    for step in range(STEPS):
        if t.dialog is not None and rng.random() < 0.3:
            t.press("esc")
            continue
        if step % 10 == 0:
            t.tick()  # the page's timers, through the shell
        t.send(random_message(rng, t.app._last.regions, SHELL_KEYS))
        if not t.running:
            return
        if t.model is t.app.base_model() and t.model.section != section:  # a click on the menu left the page
            t.app.model = t.model.go(section)


@pytest.mark.parametrize("page", PAGES, ids=[p.name for p in PAGES])
def test_page_alone_survives_random_input(page, open_page):
    rng = random.Random(page.name)
    t = open_page(page, SIZE)
    for step in range(STEPS):
        if t.dialog is not None and rng.random() < 0.3:
            t.press("esc")
            continue
        if step % 10 == 0:
            t.tick()  # the page's timers
        t.send(random_message(rng, t.app._last.regions, PAGE_KEYS))
        assert t.running
