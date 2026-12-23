"""Snake example: moves, turns and the turn queue, eating, collisions, pause, restart and the best score."""

import importlib.util
import sys
from pathlib import Path

import pytest

from tuitela import App
from tuitela.testing import Tester

EXAMPLE = Path(__file__).parents[2] / "examples" / "snake.py"
SIZE = (80, 24)


def load():
    spec = importlib.util.spec_from_file_location("example_snake", EXAMPLE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def game():
    s = load()
    return s, Tester(App(s.Snake(), s.update, s.view), SIZE)


def start(s, t: Tester, **fields) -> None:
    """Put the game in a given state (the snake heads right unless told otherwise)."""
    t.app.model = s.Snake(**fields)


def test_moves_one_square_per_tick(game):
    s, t = game
    head = t.model.body[0]
    t.tick()
    assert t.model.body[0] == (head[0] + 1, head[1]) and len(t.model.body) == s.START_LENGTH
    assert "▀" in t.screen() or "▄" in t.screen()


def test_turns_and_never_reverses(game):
    _, t = game
    x, y = t.model.body[0]
    t.press("left").tick()  # straight back into itself: ignored
    assert t.model.body[0] == (x + 1, y)
    t.press("w").tick()
    assert t.model.body[0] == (x + 1, y - 1)
    t.press("l").tick()
    assert t.model.body[0] == (x + 2, y - 1)


def test_two_quick_turns_in_one_tick_both_count(game):
    _, t = game
    x, y = t.model.body[0]
    t.press("down", "left")  # a u-turn in two keys: down first, then left
    t.tick()
    assert t.model.body[0] == (x, y + 1)
    t.tick()
    assert t.model.body[0] == (x - 1, y + 1)


def test_eating_grows_scores_and_places_food_on_a_free_square(game):
    s, t = game
    x, y = t.model.body[0]
    start(s, t, food=(x + 1, y))
    t.tick()
    assert len(t.model.body) == s.START_LENGTH + 1 and t.model.score == s.POINTS
    assert t.model.food not in t.model.body
    assert f"{s.POINTS}" in t.screen()


def test_food_is_the_same_for_the_same_seed():
    s = load()
    body = s.Snake().body
    assert s.place(body, seed=7, eaten=1) == s.place(body, seed=7, eaten=1)


def test_speed_rises_with_the_score():
    s = load()
    slow, fast = s.Snake(), s.Snake(eaten=s.FOODS_PER_LEVEL)
    assert fast.level == slow.level + 1
    assert s.update.timers(fast)[0].seconds < s.update.timers(slow)[0].seconds


def test_wall_ends_the_game_and_keeps_the_best(game):
    s, t = game
    start(s, t, body=((s.WIDTH - 1, 0), (s.WIDTH - 2, 0)), eaten=2, best=1)
    t.tick()
    assert t.model.over and t.model.best == 2 * s.POINTS
    assert "New best" in t.toasts[-1]
    assert "game over" in t.screen().lower() and s.update.timers(t.model) == []


def test_wrap_goes_through_the_wall(game):
    s, t = game
    start(s, t, body=((s.WIDTH - 1, 0), (s.WIDTH - 2, 0)))
    t.press("b").tick()
    assert t.model.wrap and not t.model.over and t.model.body[0] == (0, 0)


def test_running_into_itself_ends_the_game(game):
    s, t = game
    coil = ((5, 5), (6, 5), (6, 6), (5, 6), (4, 6))  # head at (5, 5) heading down onto (5, 6)
    start(s, t, body=coil, heading=s.DOWN)
    t.tick()
    assert t.model.over and t.toasts == []  # no score: no new best


def test_pause_stops_the_clock(game):
    s, t = game
    t.press("p")
    assert t.model.paused and s.update.timers(t.model) == [] and "paused" in t.screen().lower()
    t.press(" ")
    assert not t.model.paused and len(s.update.timers(t.model)) == 1


def test_restart_keeps_the_best_and_quits(game):
    s, t = game
    start(s, t, over=True, best=30, eaten=1)
    t.press("r")
    assert not t.model.over and t.model.best == 30 and t.model.score == 0
    assert len(t.model.body) == s.START_LENGTH
    assert "turn" in t.screen() and "restart" in t.screen()
    t.press("q")
    assert not t.running


def test_the_side_panel_shows_the_way_to_the_next_speed_until_the_last_one():
    s = load()
    for eaten, shown in ((0, True), (s.FOODS_PER_LEVEL * len(s.STEP_SECONDS), False)):
        t = Tester(App(s.Snake(eaten=eaten), s.update, s.view), (80, 24))
        assert ("next speed" in t.screen()) is shown
