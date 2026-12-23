"""Blocks: a falling-blocks puzzle. Fill rows across the well to clear them; the pieces fall faster as you go.

    uv run python examples/blocks.py

Shows: a game loop on `@update.every` (one timer per speed, each on while its level lasts, so gravity speeds up with
no clock in the model), randomness from a seed kept in the model (the same seed plays the same game, as the tests
do), a board drawn from Text spans in theme colors, side Panels, toasts and a Footer with the keys.
"""

from __future__ import annotations

import random
from functools import partial

from tuitela import App, Center, Col, Footer, Model, Panel, Row, Text, Update, fx

WIDTH, HEIGHT = 10, 20  # the well, in squares
EMPTY = " "  # a free square on the board; a taken one holds the digit of the piece that left it
TURNS = 4
KICKS = (0, 1, -1, 2, -2)  # columns a rotation tries, in order, when the piece does not fit where it is
BAG = 7  # every piece once per bag
PREVIEW = 3  # pieces shown ahead
LINES_PER_LEVEL = 10
LINE_POINTS = (0, 100, 300, 500, 800)  # by rows cleared at once, times the level
FOUR = len(LINE_POINTS) - 1
SOFT_POINTS, HARD_POINTS = 1, 2  # per row dropped
SPEEDS = (0.8, 0.7, 0.6, 0.5, 0.42, 0.35, 0.28, 0.22, 0.17, 0.13, 0.1, 0.08)  # seconds per row, by level
SEED_RANGE = 2**32
SIDE_WIDTH = 20
BOX_SIDE = 4  # the preview's width, in squares
SOLID, GHOST, HOLE = "██", "░░", " ·"

# The pieces: the side of the square box they turn in and their squares (row, col) before turning.
BAR, BOX = 0, 1
SHAPES = (
    (4, ((1, 0), (1, 1), (1, 2), (1, 3))),  # bar: four in a line
    (2, ((0, 0), (0, 1), (1, 0), (1, 1))),  # box: two by two
    (3, ((0, 0), (0, 1), (0, 2), (1, 1))),  # fork: three with one below the middle
    (3, ((0, 1), (0, 2), (1, 0), (1, 1))),  # rising step
    (3, ((0, 0), (0, 1), (1, 1), (1, 2))),  # falling step
    (3, ((0, 0), (0, 1), (0, 2), (1, 2))),  # right hook
    (3, ((0, 0), (0, 1), (0, 2), (1, 0))),  # left hook
)
COLORS = ("$primary", "$secondary", "$success", "$warning", "$error", "$fg", "$muted")

Cells = tuple[tuple[int, int], ...]


def turned(piece: int, rot: int) -> Cells:
    """The squares of `piece` in its box after `rot` clockwise turns."""
    side, squares = SHAPES[piece]
    for _ in range(rot % TURNS):
        squares = tuple((c, side - 1 - r) for r, c in squares)
    return squares


def placed(piece: int, rot: int, row: int, col: int) -> Cells:
    return tuple((row + r, col + c) for r, c in turned(piece, rot))


def fits(board: tuple[str, ...], cells: Cells) -> bool:
    return all(0 <= r < HEIGHT and 0 <= c < WIDTH and board[r][c] == EMPTY for r, c in cells)


class Blocks(Model):
    seed: int = 0
    board: tuple[str, ...] = (EMPTY * WIDTH,) * HEIGHT
    queue: tuple[int, ...] = ()  # the pieces to come
    bags: int = 0  # bags drawn: the next one shuffles with seed + bags
    piece: int = 0  # the falling piece, its turns and where its box is
    rot: int = 0
    row: int = 0
    col: int = 0
    hold: int | None = None
    held: bool = False  # the hold was used for this piece
    score: int = 0
    best: int = 0
    lines: int = 0
    paused: bool = False
    over: bool = False

    @property
    def level(self) -> int:
        return self.lines // LINES_PER_LEVEL + 1

    @property
    def speed(self) -> int:
        """The index in SPEEDS for this level."""
        return min(self.level, len(SPEEDS)) - 1

    @property
    def playing(self) -> bool:
        return not self.paused and not self.over

    @property
    def alive(self) -> bool:
        return not self.over

    @property
    def cells(self) -> Cells:
        return placed(self.piece, self.rot, self.row, self.col)

    @property
    def landing(self) -> int:
        """The row the piece's box would stop at if it dropped now."""
        row = self.row
        while fits(self.board, placed(self.piece, self.rot, row + 1, self.col)):
            row += 1
        return row


def moved(m: Blocks, rows: int = 0, cols: int = 0, turn: int = 0) -> Blocks | None:
    """The piece moved and turned, or None if it does not fit there."""
    rot = (m.rot + turn) % TURNS
    if not fits(m.board, placed(m.piece, rot, m.row + rows, m.col + cols)):
        return None
    return m.set(row=m.row + rows, col=m.col + cols, rot=rot)


def stamped(board: tuple[str, ...], cells: Cells, mark: str) -> tuple[str, ...]:
    spots = set(cells)
    return tuple("".join(mark if (r, c) in spots else square for c, square in enumerate(line))
                 for r, line in enumerate(board))


def cleared(board: tuple[str, ...]) -> tuple[tuple[str, ...], int]:
    """The board without its full rows (the rest falls), and how many went."""
    kept = tuple(line for line in board if EMPTY in line)
    gone = HEIGHT - len(kept)
    return (EMPTY * WIDTH,) * gone + kept, gone


def refilled(m: Blocks) -> Blocks:
    """A new shuffled bag at the end of the queue when it runs short."""
    if len(m.queue) > PREVIEW:
        return m
    bag = tuple(random.Random(m.seed + m.bags).sample(range(BAG), BAG))  # noqa: S311 - a game, not a secret
    return m.set(queue=m.queue + bag, bags=m.bags + 1)


def entered(m: Blocks, piece: int):
    """`piece` at the top of the well; the game ends when it has no room."""
    side = SHAPES[piece][0]
    there = m.set(piece=piece, rot=0, row=0, col=(WIDTH - side) // 2)
    if fits(there.board, there.cells):
        return there, None
    ended = there.set(over=True, best=max(m.best, m.score))
    if m.score > m.best:
        return ended, fx.toast(f"New best score: {m.score}", "success", "blocks")
    return ended, fx.toast(f"Game over with {m.score} points", "error", "blocks")


def following(m: Blocks):
    """The next piece of the queue enters."""
    full = refilled(m)
    return entered(full.set(queue=full.queue[1:]), full.queue[0])


def new_game(seed: int, best: int = 0) -> Blocks:
    game, _ = following(Blocks(seed=seed, best=best))
    return game


def locked(m: Blocks):
    """The piece joins the board where it is, full rows clear and score, and the next piece enters."""
    board, gone = cleared(stamped(m.board, m.cells, str(m.piece)))
    scored = m.set(board=board, lines=m.lines + gone, score=m.score + LINE_POINTS[gone] * m.level, held=False)
    after, cmd = following(scored)
    cheer = fx.toast("Four rows at once!", "success", "blocks") if gone == FOUR else None
    return after, [cheer, cmd]


def turning(m: Blocks, turn: int) -> Blocks:
    """Turn the piece, kicking it sideways off walls and blocks if it does not fit."""
    for kick in KICKS:
        kicked = moved(m, cols=kick, turn=turn)
        if kicked is not None:
            return kicked
    return m


def shifted(m: Blocks, cols: int) -> Blocks:
    there = moved(m, cols=cols)
    return m if there is None else there


update = Update()


@update.key("left", help="move", when="playing")
@update.key("a", "h", when="playing")
def left(m: Blocks) -> Blocks:
    return shifted(m, -1)


@update.key("right", help="move", when="playing")
@update.key("d", "l", when="playing")
def right(m: Blocks) -> Blocks:
    return shifted(m, 1)


@update.key("up", "x", help="rotate", when="playing")
def clockwise(m: Blocks) -> Blocks:
    return turning(m, 1)


@update.key("z", when="playing")
def counterclockwise(m: Blocks) -> Blocks:
    return turning(m, -1)


def fall(m: Blocks):
    """One row down; a piece that cannot go lower locks."""
    below = moved(m, rows=1)
    return locked(m) if below is None else below


@update.key("down", when="playing")
def soft_drop(m: Blocks):
    below = moved(m, rows=1)
    return locked(m) if below is None else below.set(score=below.score + SOFT_POINTS)


@update.key(" ", help="drop", when="playing")
def hard_drop(m: Blocks):
    landing = m.landing
    return locked(m.set(row=landing, score=m.score + (landing - m.row) * HARD_POINTS))


@update.key("c", help="hold", when="playing")
def keep(m: Blocks):
    """Put the piece aside (once per piece); the one kept before comes back, or the next one enters."""
    if m.held:
        return m
    aside = m.set(hold=m.piece, held=True)
    return following(aside) if m.hold is None else entered(aside, m.hold)


@update.key("p", help="pause", when="alive")
def pause(m: Blocks) -> Blocks:
    return m.set(paused=not m.paused)


@update.key("r", help="restart")
def restart(m: Blocks) -> Blocks:
    return new_game(m.seed + 1, max(m.best, m.score))


def at_speed(step: int, m: Blocks) -> bool:
    return m.playing and m.speed == step


for _step, _seconds in enumerate(SPEEDS):  # one gravity per level: only the current one runs
    update.every(_seconds, when=partial(at_speed, _step))(fall)


def square(mark: str) -> tuple[str, str]:
    return (HOLE, "$border") if mark == EMPTY else (SOLID, COLORS[int(mark)])


def falling(m: Blocks) -> dict[tuple[int, int], tuple[str, str]]:
    """The squares drawn over the board: the piece and, dim, where it would land."""
    if m.over:
        return {}
    color = COLORS[m.piece]
    ghost = dict.fromkeys(placed(m.piece, m.rot, m.landing, m.col), (GHOST, f"dim {color}"))
    return {**ghost, **dict.fromkeys(m.cells, (SOLID, color))}


def well(m: Blocks) -> Panel:
    top = falling(m)
    rows = (Text(*(top.get((r, c)) or square(m.board[r][c]) for c in range(WIDTH))) for r in range(HEIGHT))
    status = "game over" if m.over else "paused" if m.paused else None
    return Panel(*rows, title="blocks", subtitle=status, padding=0, dim=m.paused)


def preview(piece: int | None) -> Col:
    """A piece as it enters, in a box BOX_SIDE squares wide."""
    squares = set(turned(piece, 0)) if piece is not None else set()
    top = min((r for r, _ in squares), default=0)
    color = COLORS[piece] if piece is not None else "$border"
    return Col(*(Text(*((SOLID, color) if (r, c) in squares else "  " for c in range(BOX_SIDE)))
                 for r in (top, top + 1)))


def stats(m: Blocks) -> Col:
    counts = (("score", m.score), ("best", max(m.best, m.score)), ("lines", m.lines), ("level", m.level))
    return Col(*(Text((f"{name:<7}", "$muted"), (str(value), "bold")) for name, value in counts))


def view(m: Blocks):
    with Center(grow=1), Row(gap=1):
        yield well(m)
        with Col(width=SIDE_WIDTH):
            yield Panel(Col(*(preview(piece) for piece in m.queue[:PREVIEW]), gap=1), title="next")
            yield Panel(preview(m.hold), title="hold", dim=m.held)
            to_next = LINES_PER_LEVEL - m.lines % LINES_PER_LEVEL
            yield Panel(stats(m), title="score", subtitle=f"{to_next} to level {m.level + 1}")
    yield Footer()


if __name__ == "__main__":
    App(new_game(random.randrange(SEED_RANGE)), update, view, border="square").run()  # noqa: S311
