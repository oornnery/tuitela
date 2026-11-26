"""Merge: slide numbered tiles on a 4x4 board; two equal tiles that meet become their sum. Reach 2048.

    uv run python examples/merge.py

Shows: a game held in an immutable model (the board is a tuple, a move builds a new one), randomness that
follows a seed and the move count (no global random, so a test replays it), one level of undo kept in the
model, toasts for the goal and the end, and a custom `Node` that draws the board: tiles colored by a scale
blended from theme tokens, and a merged tile that flashes on the App's clock (`Tween`, no frame counter).
Arrows, WASD or hjkl slide; u undoes the last move; r starts a new game; ctrl+t switches the theme.
"""

from __future__ import annotations

import random
import time
from typing import Literal

from tuitela import App, Center, Col, Footer, Header, Model, Panel, Style, Tween, Update, blend, fx, gradient, markup
from tuitela.core.state import set_at
from tuitela.widget import Buffer, Node, Rect

Direction = Literal["left", "right", "up", "down"]

SIZE = 4  # tiles per side
CELLS = SIZE * SIZE
EMPTY = (0,) * CELLS
GOAL = 2048
FOUR_CHANCE = 0.1  # share of new tiles that are a 4 instead of a 2
TITLE = "merge"

TILE_W, TILE_H = 7, 3  # cells per tile: about square on a terminal
GAP_X, GAP_Y = 2, 1  # space between tiles (two columns look as wide as one row)
BOARD_W = SIZE * TILE_W + (SIZE - 1) * GAP_X
BOARD_H = SIZE * TILE_H + (SIZE - 1) * GAP_Y
SCALE = ("$secondary", "$primary", "$success", "$warning", "$error")  # 2 up to the goal, low to high
STEPS = GOAL.bit_length() - 1  # one color per power of two up to the goal
POP_FRAMES = 8  # a merged tile flashes for this many frames (30 per second)
POP_GLOW = 0.6  # how close to $fg a merged tile starts

ROWS: tuple[tuple[int, ...], ...] = tuple(tuple(r * SIZE + c for c in range(SIZE)) for r in range(SIZE))
COLUMNS: tuple[tuple[int, ...], ...] = tuple(zip(*ROWS, strict=True))
# the cells of each line in the order a move pushes them: the wall the tiles slide to comes first
LINES: dict[Direction, tuple[tuple[int, ...], ...]] = {
    "left": ROWS,
    "right": tuple(row[::-1] for row in ROWS),
    "up": COLUMNS,
    "down": tuple(column[::-1] for column in COLUMNS),
}


def slide(line: tuple[int, ...]) -> tuple[tuple[int, ...], int, tuple[int, ...]]:
    """One line pushed toward its start: (the new line, points gained, positions of the merged tiles). Each tile
    merges at most once per move, and the pair nearest the wall merges first: 2 2 2 2 -> 4 4, 4 4 4 -> 8 4."""
    tiles = tuple(v for v in line if v)
    out: tuple[int, ...] = ()
    merged: tuple[int, ...] = ()
    i = 0
    while i < len(tiles):
        if i + 1 < len(tiles) and tiles[i] == tiles[i + 1]:
            merged += (len(out),)
            out += (tiles[i] * 2,)
            i += 2
        else:
            out += (tiles[i],)
            i += 1
    return out + (0,) * (len(line) - len(out)), sum(out[k] for k in merged), merged


def shift(board: tuple[int, ...], direction: Direction) -> tuple[tuple[int, ...], int, tuple[int, ...]]:
    """The board after a move: (the new board, points gained, cells of the merged tiles)."""
    lines = LINES[direction]
    slid = tuple(slide(tuple(board[i] for i in line)) for line in lines)
    placed = {i: v for line, (row, _, _) in zip(lines, slid, strict=True) for i, v in zip(line, row, strict=True)}
    merged = tuple(line[k] for line, (_, _, spots) in zip(lines, slid, strict=True) for k in spots)
    return tuple(placed[i] for i in range(CELLS)), sum(gained for _, gained, _ in slid), merged


def stuck(board: tuple[int, ...]) -> bool:
    return all(shift(board, direction)[0] == board for direction in LINES)


def dice(seed: int, moves: int) -> random.Random:
    """The randomness of one move: the same game and move always draw the same tile."""
    return random.Random(f"{seed}:{moves}")  # noqa: S311  # a game's dice, not a secret


def spawn(board: tuple[int, ...], rng: random.Random) -> tuple[int, ...]:
    """A new 2 (sometimes a 4) in a free cell."""
    free = tuple(i for i, v in enumerate(board) if not v)
    if not free:
        return board
    return set_at(board, rng.choice(free), 4 if rng.random() < FOUR_CHANCE else 2)


class Game(Model):
    board: tuple[int, ...] = EMPTY  # row by row, 0 for an empty cell
    seed: int = 0
    score: int = 0
    best: int = 0
    moves: int = 0
    won: bool = False  # the goal was reached (its toast showed once)
    previous: tuple[int, ...] = ()  # the board before the last move: what undo brings back
    previous_score: int = 0
    merged: tuple[int, ...] = ()  # cells that merged in the last move: they flash
    pop: Tween = Tween(0.0, 0.0)  # the flash, from bright to the tile's color

    @property
    def over(self) -> bool:
        return stuck(self.board)


def fresh(seed: int, best: int = 0) -> Game:
    """A new game: two tiles on an empty board."""
    rng = dice(seed, 0)
    return Game(board=spawn(spawn(EMPTY, rng), rng), seed=seed, best=best)


def play(m: Game, direction: Direction):
    board, gained, merged = shift(m.board, direction)
    if board == m.board:  # nothing moved: no new tile, no move counted
        return m
    moves, score = m.moves + 1, m.score + gained
    moved = m.set(board=spawn(board, dice(m.seed, moves)), score=score, best=max(m.best, score), moves=moves,
                  previous=m.board, previous_score=m.score, merged=merged,
                  pop=Tween(1.0, 0.0, frames=POP_FRAMES, ease="out").started())
    if moved.over:
        return moved, fx.toast(f"No moves left. Score {score}.", "warning", TITLE)
    if not m.won and max(board) >= GOAL:
        return moved.set(won=True), fx.toast(f"You made {GOAL}! Keep going for a bigger tile.", "success", TITLE)
    return moved


update = Update()


@update.key("left", help="slide")
@update.key("a", "h")
def left(m: Game):
    return play(m, "left")


@update.key("right", help="slide")
@update.key("d", "l")
def right(m: Game):
    return play(m, "right")


@update.key("up", help="slide")
@update.key("w", "k")
def up(m: Game):
    return play(m, "up")


@update.key("down", help="slide")
@update.key("s", "j")
def down(m: Game):
    return play(m, "down")


@update.key("u", help="undo")
def undo(m: Game) -> Game:
    if not m.previous:
        return m
    return m.set(board=m.previous, score=m.previous_score, moves=m.moves - 1, previous=(), merged=())


@update.key("r", help="restart")
def restart(m: Game) -> Game:
    return fresh(m.seed + 1, best=m.best)


def tile_color(value: int, colors: list) -> str:
    if not value:
        return "$surface"
    return colors[min(value.bit_length() - 2, len(colors) - 1)]


class Board(Node):
    """The tiles, each a block with its number in the middle; merged tiles flash while `pop` runs."""

    __slots__ = ("cells", "merged", "pop")

    def __init__(self, cells: tuple[int, ...], merged: tuple[int, ...], pop: Tween, **layout) -> None:
        super().__init__(None, **layout)
        self.cells = cells
        self.merged = merged
        self.pop = pop

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, BOARD_W), BOARD_H

    def _render(self, buf: Buffer, rect: Rect) -> None:
        colors = gradient(SCALE, STEPS)  # here, not at import: the theme can change
        glow = self.pop.at(buf) * POP_GLOW
        for i, value in enumerate(self.cells):
            row, column = divmod(i, SIZE)
            tile = Rect(rect.x + column * (TILE_W + GAP_X), rect.y + row * (TILE_H + GAP_Y), TILE_W, TILE_H)
            bg = tile_color(value, colors)
            if i in self.merged:
                bg = blend(bg, "$fg", glow)
            buf.fill(tile, " ", Style(bg=bg).cell, rect)
            if value:
                label = str(value)
                x = tile.x + (TILE_W - len(label)) // 2
                buf.put(x, tile.y + TILE_H // 2, label, Style(fg="$bg", bg=bg, bold=True).cell, rect)


def view(m: Game):
    status = "game over" if m.over else f"{GOAL} reached" if m.won else None
    with Col(grow=1):
        yield Header(TITLE, "slide equal tiles together", right=status)
        with Center(grow=1), Col(gap=1):
            yield Center(markup(f"[$muted]score[/] [bold]{m.score}[/]   [$muted]best[/] [bold]{m.best}[/]   "
                                f"[$muted]moves[/] [bold]{m.moves}[/]"))
            yield Panel(Board(m.board, m.merged, m.pop), padding=(1, 2))
        yield Footer()


if __name__ == "__main__":
    App(fresh(time.time_ns()), update, view, border="square").run()
