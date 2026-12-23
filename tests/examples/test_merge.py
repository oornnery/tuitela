"""Merge example: the slide and merge rules, spawns, score, undo, game over, the win toast and restart."""

import importlib.util
import sys
from pathlib import Path

import pytest

from tuitela import App
from tuitela.testing import Tester

EXAMPLE = Path(__file__).parents[2] / "examples" / "merge.py"
SCREEN = (80, 24)
_ = 0  # an empty cell, so the boards below read as grids


def load():
    spec = importlib.util.spec_from_file_location("example_merge", EXAMPLE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


merge = load()


def start(board: tuple[int, ...], seed: int = 1) -> Tester:
    return Tester(App(merge.Game(board=board, seed=seed), merge.update, merge.view), SCREEN)


def tiles(board: tuple[int, ...]) -> int:
    return sum(1 for v in board if v)


@pytest.mark.parametrize(("line", "slid", "gained", "merged"), [
    ((2, 2, 2, 2), (4, 4, _, _), 8, (0, 1)),
    ((2, 2, 4, _), (4, 4, _, _), 4, (0,)),  # the new 4 does not merge again in the same move
    ((4, 4, 4, _), (8, 4, _, _), 8, (0,)),  # the pair nearest the wall merges first
    ((_, 2, _, 2), (4, _, _, _), 4, (0,)),
    ((2, 4, 8, 16), (2, 4, 8, 16), 0, ()),
    ((_, _, _, _), (_, _, _, _), 0, ()),
])
def test_slide_moves_tiles_to_the_wall_and_merges_each_pair_once(line, slid, gained, merged):
    assert merge.slide(line) == (slid, gained, merged)


PAIR_IN_ROW = (_, _, _, _,
               _, 2, 2, _,
               _, _, _, _,
               _, _, _, _)
PAIR_IN_COLUMN = (_, _, _, _,
                  _, 2, _, _,
                  _, 2, _, _,
                  _, _, _, _)


@pytest.mark.parametrize(("keys", "board", "cell"), [
    (("left", "a", "h"), PAIR_IN_ROW, 4),
    (("right", "d", "l"), PAIR_IN_ROW, 7),
    (("up", "w", "k"), PAIR_IN_COLUMN, 1),
    (("down", "s", "j"), PAIR_IN_COLUMN, 13),
])
def test_every_direction_slides_merges_and_spawns_one_tile(keys, board, cell):
    for key in keys:
        t = start(board)
        t.press(key)
        assert t.model.board[cell] == 4 and t.model.merged == (cell,)
        assert tiles(t.model.board) == 2  # the merged 4 and one new tile
        assert set(t.model.board) <= {0, 2, 4} and t.model.moves == 1 and t.model.score == 4


def test_a_move_that_changes_nothing_spawns_nothing():
    board = (2, 4, _, _) + (_,) * 12
    t = start(board)
    t.press("left", "up")
    assert t.model.board == board and t.model.moves == 0
    t.press("right")
    assert t.model.board[2:4] == (2, 4) and tiles(t.model.board) == 3 and t.model.moves == 1


def test_score_adds_every_merge_and_best_follows_it():
    t = start((2, 2, 4, 4) + (_,) * 12)
    t.press("left")
    assert t.model.board[:2] == (4, 8) and t.model.score == 12 and t.model.best == 12
    assert "12" in t.screen() and "moves 1" in t.screen()


def test_undo_goes_back_one_move():
    before = (2, 2, 4, 4) + (_,) * 12
    t = start(before)
    t.press("left")
    t.press("u")
    assert t.model.board == before and t.model.score == 0 and t.model.moves == 0 and t.model.best == 12
    t.press("u")  # nothing before the first move
    assert t.model.board == before
    t.press("left")  # the same move again spawns the same tile: the randomness follows the seed and the moves
    again = t.model.board
    t.press("u", "left")
    assert t.model.board == again


def test_undo_goes_back_several_moves():
    t = start((2, 2) + (_,) * 14)
    boards = []
    for way in ("left", "down", "right", "up"):
        boards.append((t.model.board, t.model.score))
        t.press(way)
    moves = t.model.moves
    for board in reversed(boards[-moves:]):
        t.press("u")
        assert (t.model.board, t.model.score) == board
    assert t.model.moves == 0


def test_a_board_with_no_move_left_ends_the_game():
    t = start((2, 4, 2, 4,
                4, 2, 4, 2,
                2, 4, 2, 8,
                16, 32, _, 64))
    t.press("left")  # 64 slides; the new tile fills the last gap, next to an 8 and a 64
    assert t.model.over and "No moves left" in t.toasts[-1]
    assert "game over" in t.screen()
    board = t.model.board
    t.press("right", "up", "down")
    assert t.model.board == board
    t.press("u")
    assert not t.model.over


def test_reaching_the_goal_shows_a_toast_once_and_play_goes_on():
    t = start((1024, 1024, _, _) + (_,) * 12)
    t.press("left")
    assert t.model.board[0] == merge.GOAL and t.model.won and "2048" in t.toasts[-1]
    shown = len(t.toasts)
    t.press("right")
    assert t.model.moves == 2 and len(t.toasts) == shown


def test_fresh_games_follow_the_seed():
    assert merge.fresh(5).board == merge.fresh(5).board
    assert tiles(merge.fresh(5).board) == 2


def test_restart_keeps_the_best_score_and_starts_a_new_board():
    t = start((2, 2) + (_,) * 14)
    t.press("left", "r")
    assert t.model.score == 0 and t.model.moves == 0 and t.model.best == 4 and tiles(t.model.board) == 2
    assert t.model.seed == 2 and t.model.past == ()


def test_the_screen_fits_80_by_24_with_tiles_and_keys():
    t = start((2048, 4, _, _) + (_,) * 12)
    screen = t.screen()
    assert "merge" in screen and "2048" in screen and "best" in screen
    t.press("right")  # undo shows once there is a move to take back
    screen = t.screen()
    assert "←/→/↑/↓ slide" in screen and "u undo" in screen and "r restart" in screen
