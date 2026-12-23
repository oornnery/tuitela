"""Blocks example: moves, rotation with kicks, gravity, locking, clearing rows, drops, hold, pause and the end."""

import importlib.util
import sys
from pathlib import Path

import pytest

from tuitela import App
from tuitela.testing import Tester

EXAMPLE = Path(__file__).parents[2] / "examples" / "blocks.py"
SIZE = (80, 24)
SEED = 7


def load():
    spec = importlib.util.spec_from_file_location("example_blocks", EXAMPLE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def game():
    b = load()
    return b, Tester(App(b.new_game(SEED), b.update, b.view), SIZE)


def with_piece(t: Tester, piece: int, **fields) -> None:
    """Put `piece` in play at the spawn point (or where `fields` say)."""
    b = sys.modules["example_blocks"]
    t.app.model = t.model.set(**{"piece": piece, "rot": 0, "row": 0, "col": b.WIDTH // 2 - 1, **fields})


def filled(b, rows: int, *, hole: range) -> tuple[str, ...]:
    """A board whose bottom `rows` rows are full except the columns in `hole`."""
    line = "".join(b.EMPTY if c in hole else "0" for c in range(b.WIDTH))
    return (b.EMPTY * b.WIDTH,) * (b.HEIGHT - rows) + (line,) * rows


def test_the_bag_is_seeded_and_holds_each_piece_once():
    b = load()
    first, again = b.new_game(SEED), b.new_game(SEED)
    assert (first.piece, first.queue) == (again.piece, again.queue)
    assert sorted((first.piece, *first.queue[:b.BAG - 1])) == list(range(b.BAG))
    assert (first.piece, first.queue) != ((g := b.new_game(SEED + 1)).piece, g.queue)


def test_moves_stop_at_the_walls(game):
    b, t = game
    with_piece(t, b.BOX)
    t.press(*["left"] * b.WIDTH)
    assert min(c for _, c in t.model.cells) == 0
    t.press(*["d"] * b.WIDTH)
    assert max(c for _, c in t.model.cells) == b.WIDTH - 1
    t.press("h", "a")
    assert max(c for _, c in t.model.cells) == b.WIDTH - 3


def test_rotation_turns_both_ways_and_kicks_off_the_wall(game):
    b, t = game
    with_piece(t, b.BAR)
    t.press("up")
    assert t.model.rot == 1 and len({c for _, c in t.model.cells}) == 1
    t.press(*["right"] * b.WIDTH)
    assert max(c for _, c in t.model.cells) == b.WIDTH - 1
    t.press("z")  # flat again: no room at the wall, so it kicks one column left
    assert t.model.rot == 0 and max(c for _, c in t.model.cells) == b.WIDTH - 1
    t.press("x", "x")
    assert t.model.rot == 2


def test_a_rotation_with_no_room_does_nothing(game):
    b, t = game
    with_piece(t, b.BAR, rot=1, col=-2)  # standing in the first column
    walls = tuple(b.EMPTY + "0" * (b.WIDTH - 1) for _ in range(b.HEIGHT))
    t.app.model = t.model.set(board=walls)
    before = t.model
    t.press("up", "z")
    assert t.model.rot == before.rot and t.model.cells == before.cells


def test_gravity_runs_only_while_playing(game):
    b, t = game
    assert len(b.update.timers(t.model)) == 1
    row = t.model.row
    t.tick()
    assert t.model.row == row + 1
    t.press("p")
    assert t.model.paused and b.update.timers(t.model) == [] and "paused" in t.screen()
    t.press("left", "down", " ")
    assert t.model.row == row + 1 and t.model.score == 0
    t.press("p")
    assert not t.model.paused and len(b.update.timers(t.model)) == 1


def test_landing_locks_the_piece_and_brings_the_next(game):
    b, t = game
    with_piece(t, b.BOX)
    coming = t.model.queue[0]
    t.app.model = t.model.set(row=t.model.landing)
    t.tick()
    assert t.model.board[-1].count(str(b.BOX)) == 2 and t.model.board[-2].count(str(b.BOX)) == 2
    assert t.model.piece == coming and t.model.row == 0


def test_soft_drop_moves_down_and_scores(game):
    _, t = game
    row = t.model.row
    t.press("down", "down")
    assert t.model.row == row + 2 and t.model.score == 2


def test_hard_drop_lands_at_the_ghost_and_scores_the_rows(game):
    b, t = game
    with_piece(t, b.BOX)
    landing = t.model.landing
    assert landing == b.HEIGHT - 2 and "░░" in t.screen()
    t.press(" ")
    assert t.model.board[-1].count(str(b.BOX)) == 2 and t.model.score == landing * b.HARD_POINTS


def test_a_full_row_clears_and_scores_by_level(game):
    b, t = game
    with_piece(t, b.BAR, col=0, board=filled(b, 1, hole=range(4)), lines=b.LINES_PER_LEVEL)
    assert t.model.level == 2
    dropped = t.model.landing * b.HARD_POINTS
    t.press(" ")
    assert t.model.lines == b.LINES_PER_LEVEL + 1 and t.model.board == (b.EMPTY * b.WIDTH,) * b.HEIGHT
    assert t.model.score == dropped + b.LINE_POINTS[1] * 2


def test_four_rows_at_once_show_a_toast(game):
    b, t = game
    with_piece(t, b.BAR, rot=1, board=filled(b, 4, hole=range(9, 10)))
    t.press(*["right"] * b.WIDTH, " ")
    assert t.model.lines == 4 and t.model.score >= b.LINE_POINTS[4]
    assert any("Four rows" in message for message in t.toasts)


def test_speed_rises_with_the_lines(game):
    b, t = game
    slow = b.update.timers(t.model)[0].seconds
    t.app.model = t.model.set(lines=b.LINES_PER_LEVEL * 3)
    fast = b.update.timers(t.model)
    assert len(fast) == 1 and fast[0].seconds < slow


def test_hold_keeps_a_piece_once_per_piece(game):
    _, t = game
    first, coming = t.model.piece, t.model.queue[0]
    t.press("c")
    assert t.model.hold == first and t.model.piece == coming
    t.press("c")  # once per piece
    assert t.model.hold == first and t.model.piece == coming
    t.press(" ", "c")  # a new piece: it swaps with the held one
    assert t.model.piece == first and t.model.hold != first and t.model.row == 0


def test_game_over_when_a_new_piece_cannot_enter(game):
    b, t = game
    stack = ("0" * (b.WIDTH - 1) + b.EMPTY,) * (b.HEIGHT - 2)  # high, but no row full
    with_piece(t, b.BOX, board=(b.EMPTY * b.WIDTH,) * 2 + stack)
    t.press(" ")  # it locks in the top rows, where every piece enters
    assert t.model.over and any("Game over" in message for message in t.toasts)
    assert b.update.timers(t.model) == [] and "game over" in t.screen()
    score = t.model.score
    t.press("left", " ", "p")
    assert t.model.score == score and not t.model.paused


def test_restart_starts_a_new_game(game):
    b, t = game
    t.press(" ", " ", "p", "r")
    assert t.model.score == 0 and t.model.lines == 0 and not t.model.paused and not t.model.over
    assert t.model.board == (b.EMPTY * b.WIDTH,) * b.HEIGHT and t.model.hold is None


def test_the_screen_fits_80x24_with_the_side_panels_and_keys(game):
    _, t = game
    screen = t.screen()
    for word in ("next", "hold", "score", "lines", "level", "██", "move", "rotate", "drop", "pause"):
        assert word in screen, word


def test_the_best_score_survives_a_restart_and_a_new_one_is_told(game):
    b, t = game
    stack = ("0" * (b.WIDTH - 1) + b.EMPTY,) * (b.HEIGHT - 2)
    with_piece(t, b.BOX, board=(b.EMPTY * b.WIDTH,) * 2 + stack, score=500, best=100)
    t.press(" ")
    assert t.model.best >= 500 and "New best" in t.toasts[-1]
    best = t.model.best
    t.press("r")
    assert t.model.score == 0 and t.model.best == best and f"best   {best}" in t.screen()


def test_three_coming_pieces_and_the_lines_to_the_next_level_show(game):
    b, t = game
    t.app.model = t.model.set(lines=b.LINES_PER_LEVEL - 1)
    assert "1 to level 2" in t.resize(*t.size).screen()
    assert len(t.model.queue) >= b.PREVIEW == 3
