"""Snake: eat, grow and speed up on a board drawn with half blocks.

    uv run python examples/snake.py

Shows: a custom `Node` that draws two board rows per terminal row ("▀" with a foreground and a background
color), one `@update.every` timer per speed level (only the one of the current level runs, through a `when`
made with `functools.partial`), a turn queue so two quick keys in one move both count, food from a seeded
`random.Random` (the same seed gives the same game), a toast on a new best score and a side Panel
with a Progress to the next speed.
Keys: arrows, WASD or hjkl turn; space or p pauses; b switches walls and wrap; r restarts; q quits.
"""

from __future__ import annotations

import random
import time
from functools import partial

from tuitela import App, Center, Col, Footer, Key, Model, Panel, Progress, Row, Text, Update, fx
from tuitela.render.style import CellStyle, Style
from tuitela.widget import Buffer, Node, Rect

Point = tuple[int, int]

WIDTH, HEIGHT = 48, 40  # board squares; a terminal row holds two of them, so it takes 48x20 cells
START_LENGTH = 3
POINTS = 10  # score for each food
FOODS_PER_LEVEL = 5  # foods eaten before the snake speeds up
STEP_SECONDS = (0.2, 0.16, 0.13, 0.1, 0.08, 0.065)  # seconds between two moves at each speed level
MAX_TURNS = 3  # turns kept for the next moves: a quick burst of keys is not lost
SIDE_WIDTH = 24
EMPTY = "$surface"  # the color of a free square

UP, DOWN, LEFT, RIGHT = (0, -1), (0, 1), (-1, 0), (1, 0)
DIRECTIONS = {
    "up": UP, "w": UP, "k": UP,
    "down": DOWN, "s": DOWN, "j": DOWN,
    "left": LEFT, "a": LEFT, "h": LEFT,
    "right": RIGHT, "d": RIGHT, "l": RIGHT,
}

START_BODY = tuple((WIDTH // 4 - i, HEIGHT // 2) for i in range(START_LENGTH))  # head first
FIRST_FOOD = (WIDTH * 3 // 4, HEIGHT // 2)  # straight ahead: the first food is always reachable


class Snake(Model):
    body: tuple[Point, ...] = START_BODY  # head first
    heading: Point = RIGHT
    turns: tuple[Point, ...] = ()  # pressed but not taken yet, oldest first
    food: Point = FIRST_FOOD
    seed: int = 0  # with `eaten`, picks where the next food goes
    eaten: int = 0
    best: int = 0
    paused: bool = False
    over: bool = False
    wrap: bool = False  # True: the snake goes through a wall and comes back on the other side

    @property
    def score(self) -> int:
        return self.eaten * POINTS

    @property
    def level(self) -> int:
        """The speed level, from 0: it rises every FOODS_PER_LEVEL foods, up to the last one."""
        return min(self.eaten // FOODS_PER_LEVEL, len(STEP_SECONDS) - 1)

    @property
    def running(self) -> bool:
        return not self.paused and not self.over


def place(body: tuple[Point, ...], seed: int, eaten: int) -> Point | None:
    """A free square for the next food, the same for the same game and number of foods; None if the board is full."""
    taken = set(body)
    free = [(x, y) for y in range(HEIGHT) for x in range(WIDTH) if (x, y) not in taken]
    rng = random.Random(f"{seed}/{eaten}")  # noqa: S311  # nosec B311 - a game: a seed makes it reproducible
    return rng.choice(free) if free else None


def ahead(head: Point, heading: Point, wrap: bool) -> Point:
    x, y = head[0] + heading[0], head[1] + heading[1]
    return (x % WIDTH, y % HEIGHT) if wrap else (x, y)


def on_board(p: Point) -> bool:
    return 0 <= p[0] < WIDTH and 0 <= p[1] < HEIGHT


def finish(m: Snake):
    """Game over: keep the best score, and say so when this game beat it."""
    ended = m.set(over=True, turns=(), best=max(m.best, m.score))
    if m.score > m.best:
        return ended, fx.toast(f"New best score: {m.score}", "success", "Snake")
    return ended


def eat(m: Snake):
    food = place(m.body, m.seed, m.eaten + 1)
    fed = m.set(eaten=m.eaten + 1)
    return finish(fed) if food is None else fed.set(food=food)


def step(m: Snake):
    """One move: take the next queued turn, then move, eat or crash."""
    heading, turns = (m.turns[0], m.turns[1:]) if m.turns else (m.heading, ())
    head = ahead(m.body[0], heading, m.wrap)
    grows = head == m.food
    rest = m.body if grows else m.body[:-1]  # the tail moves away unless the snake grows
    if not on_board(head) or head in rest:
        return finish(m)
    moved = m.set(body=(head, *rest), heading=heading, turns=turns)
    return eat(moved) if grows else moved


def at_level(m: Snake, level: int) -> bool:
    return m.running and m.level == level


update = Update()
for _level, _seconds in enumerate(STEP_SECONDS):  # one clock per speed; only the current level's runs
    update.every(_seconds, when=partial(at_level, level=_level))(step)


@update.key("up", "down", "left", "right", help="turn", when="running")
@update.key("w", "a", "s", "d", "h", "j", "k", "l", when="running")
def turn(m: Snake, key: Key) -> Snake:
    """Queue a turn; one back into the snake, or the way it already goes, is ignored."""
    direction = DIRECTIONS[key.name]
    last = m.turns[-1] if m.turns else m.heading
    if len(m.turns) >= MAX_TURNS or direction in (last, (-last[0], -last[1])):
        return m
    return m.set(turns=(*m.turns, direction))


@update.key(" ", "p", help="pause", unless="over")
def pause(m: Snake) -> Snake:
    return m.set(paused=not m.paused)


@update.key("b", help="walls/wrap")
def switch_walls(m: Snake) -> Snake:
    return m.set(wrap=not m.wrap)


@update.key("r", help="restart")
def restart(m: Snake) -> Snake:
    return Snake(seed=m.seed + 1, best=m.best, wrap=m.wrap)


class Board(Node):
    """The board, two squares per terminal cell: the food, the snake and its head."""

    def __init__(self, m: Snake, **layout) -> None:
        super().__init__(**layout)
        body = "$muted" if m.over else "$success"
        self.colors = {m.food: "$error", **dict.fromkeys(m.body, body), m.body[0]: "$warning"}

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, WIDTH), HEIGHT // 2

    def _render(self, buf: Buffer, rect: Rect) -> None:
        colors = self.colors
        cells: dict[tuple[str, str], CellStyle] = {}  # per frame: a cell resolves its colors with the theme
        for row in range(min(rect.h, HEIGHT // 2)):
            for x in range(min(rect.w, WIDTH)):
                pair = (colors.get((x, row * 2), EMPTY), colors.get((x, row * 2 + 1), EMPTY))
                cell = cells.get(pair)
                if cell is None:  # "▀": the top square is the foreground, the bottom one the background
                    cell = cells[pair] = Style(fg=pair[0], bg=pair[1]).cell
                buf.put(rect.x + x, rect.y + row, "▀", cell, rect)


def stat(name: str, value: object) -> Text:
    return Text((name.ljust(8), "$muted"), (str(value), "bold"))


def side(m: Snake):
    with Panel(title="score", width=SIDE_WIDTH), Col(gap=1):
        with Col():
            yield stat("score", m.score)
            yield stat("best", m.best)
            yield stat("length", len(m.body))
            yield stat("speed", f"{m.level + 1}/{len(STEP_SECONDS)}")
            yield stat("walls", "wrap" if m.wrap else "solid")
        if m.level < len(STEP_SECONDS) - 1:
            with Col():
                yield Text("next speed", style="$muted")
                yield Progress(m.eaten % FOODS_PER_LEVEL / FOODS_PER_LEVEL, style="$success", grow=1)
        if m.over:
            yield Text(("Game over", "bold $error"), (f"\nscore {m.score} · best {m.best}", "$muted"))
            yield Text("r to play again", style="$muted")
        elif m.paused:
            yield Text("Paused", style="bold $warning")


def view(m: Snake):
    title = "game over" if m.over else "paused" if m.paused else "snake"
    kind = "error" if m.over else "warning" if m.paused else None
    with Col(grow=1):
        with Center(grow=1), Row(gap=1):
            yield Panel(Board(m), title=title, kind=kind, padding=0)
            yield from side(m)
        yield Footer()


if __name__ == "__main__":
    App(Snake(seed=time.time_ns()), update, view).run()
