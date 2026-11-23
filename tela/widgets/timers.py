"""Tempo e medidores: Stopwatch, Countdown, format_duration, Gauge (arco braille) e Heatmap.

    relogio: Stopwatch = Stopwatch()                          # no model
    m.set(relogio=m.relogio.tick(1 / 10))                     # a cada Tick de every(1/10, Tick())
    Text(format_duration(m.relogio.elapsed))                  # na view
    Gauge(m.cpu / 100, label="cpu")
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Union

from ..core.state import Model
from ..render.anim import gradient
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node
from ..render.style import Style, StyleLike
from ..render.text import str_width
from .visual import BrailleCanvas

# ---------------------------------------------------------------- duração

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600


def format_duration(seconds: float) -> str:
    """Segundos como "mm:ss" (ou "h:mm:ss" a partir de uma hora). Frações são descartadas."""
    if seconds < 0:
        raise ValueError(f"format_duration: segundos não podem ser negativos (recebi {seconds})")
    total = int(seconds)
    hours, rest = divmod(total, SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, SECONDS_PER_MINUTE)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes:02}:{secs:02}"


def _check_delta(seconds: float) -> None:
    if seconds < 0:
        raise ValueError(f"tick: seconds não pode ser negativo (recebi {seconds})")


class Stopwatch(Model):
    """Cronômetro. `tick(seconds)` soma o tempo só quando está rodando (determinístico em testes).

        s = Stopwatch().start().tick(1.5)     # s.elapsed == 1.5
    """

    elapsed: float = 0.0
    running: bool = False

    def start(self) -> Stopwatch:
        return self.set(running=True)

    def pause(self) -> Stopwatch:
        return self.set(running=False)

    def toggle(self) -> Stopwatch:
        return self.set(running=not self.running)

    def reset(self) -> Stopwatch:
        return Stopwatch()

    def tick(self, seconds: float) -> Stopwatch:
        _check_delta(seconds)
        return self.set(elapsed=self.elapsed + seconds) if self.running else self


class Countdown(Model):
    """Contagem regressiva de `total` segundos; para sozinha no zero.

        c = Countdown(60).start().tick(1)     # c.remaining == 59; c.ratio é a fração já passada
    """

    total: float = 60.0
    remaining: float = math.inf  # o padrão começa cheio (limitado a `total`)
    running: bool = False

    def __post_init__(self) -> None:
        if self.total <= 0:
            raise ValueError(f"Countdown: total precisa ser > 0 (recebi {self.total})")
        remaining = min(self.total, max(0.0, self.remaining))
        object.__setattr__(self, "remaining", remaining)

    @property
    def done(self) -> bool:
        return self.remaining == 0

    @property
    def ratio(self) -> float:
        """Fração do tempo que já passou (0 no começo, 1 no fim): pronta para Gauge ou Progress."""
        return (self.total - self.remaining) / self.total

    def start(self) -> Countdown:
        return self.set(running=not self.done)

    def pause(self) -> Countdown:
        return self.set(running=False)

    def toggle(self) -> Countdown:
        return self.pause() if self.running else self.start()

    def reset(self) -> Countdown:
        return Countdown(self.total)

    def tick(self, seconds: float) -> Countdown:
        _check_delta(seconds)
        if not self.running:
            return self
        remaining = max(0.0, self.remaining - seconds)
        return self.set(remaining=remaining, running=remaining > 0)


# ---------------------------------------------------------------- gauge

GAUGE_WIDTH = 20  # colunas quando há espaço
DOTS_PER_ROW = 4
ARC_THICKNESS = 2  # em pontos braille


class Gauge(Node):
    """Medidor em meio arco desenhado com braille; a parte cheia usa `style`, o resto `$border`.

        Gauge(0.72, label="cpu", style="$warning")
    """

    __slots__ = ("label", "ratio")

    def __init__(self, ratio: float, *, label: str = "", style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, **layout)
        if not 0 <= ratio <= 1:
            raise ValueError(f"Gauge: ratio precisa estar entre 0 e 1 (recebi {ratio})")
        self.ratio, self.label = ratio, label

    @staticmethod
    def _rows(cols: int) -> int:
        return math.ceil(cols / DOTS_PER_ROW)  # raio (cols - 1) pontos + a linha da base

    def _measure(self, max_w: int) -> tuple[int, int]:
        w = min(max_w, GAUGE_WIDTH)
        return w, self._rows(w) + 1

    def _arc(self, cols: int, rows: int, until: float) -> BrailleCanvas:
        canvas = BrailleCanvas(cols, rows)
        radius = cols - 1
        center_x, center_y = (canvas.w - 1) / 2, radius
        samples = max(1, round(math.pi * radius * 2))
        for i in range(round(samples * until) + 1):
            angle = math.pi * (1 - i / samples)
            for r in range(radius - ARC_THICKNESS + 1, radius + 1):
                canvas.set(round(center_x + r * math.cos(angle)), round(center_y - r * math.sin(angle)))
        return canvas

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cols, rows = rect.w, min(self._rows(rect.w), max(0, rect.h - 1))
        back, full = self._arc(cols, rows, 1.0), self._arc(cols, rows, self.ratio) if self.ratio else None
        empty, on = Style(fg="$border").cell, self.style.cell
        for r, line in enumerate(back.rows_text()):
            filled = full.cells[r] if full else [0] * cols
            for c, ch in enumerate(line):
                if filled[c]:
                    buf.put(rect.x + c, rect.y + r, chr(0x2800 + filled[c]), on, rect)
                elif ch != "⠀":
                    buf.put(rect.x + c, rect.y + r, ch, empty, rect)
        text = f"{self.label} {self.ratio:.0%}".strip()
        x = rect.x + max(0, (rect.w - str_width(text)) // 2)
        buf.put(x, rect.y + rows, text, (self.style | Style(bold=True)).cell, rect)


# ---------------------------------------------------------------- heatmap

LEVELS = 5  # tons do mapa (o primeiro é "zero")
CELL = "■"
CELL_WIDTH = 2  # quadradinho + espaço
DAYS_IN_WEEK = 7
HeatValues = Union[Mapping[date, float], Sequence[Sequence[float]]]


def _grid_from_days(values: Mapping[date, float]) -> list[list[float | None]]:
    """Uma coluna por semana (segunda a domingo), como no GitHub. Dias fora do intervalo ficam None."""
    first, last = min(values), max(values)
    start = first - timedelta(days=first.weekday())
    weeks = (last - start).days // DAYS_IN_WEEK + 1
    grid: list[list[float | None]] = [[None] * weeks for _ in range(DAYS_IN_WEEK)]
    for week in range(weeks):
        for weekday in range(DAYS_IN_WEEK):
            day = start + timedelta(days=week * DAYS_IN_WEEK + weekday)
            if first <= day <= last:
                grid[weekday][week] = values.get(day, 0)
    return grid


class Heatmap(Node):
    """Mapa de calor estilo contribuições do GitHub. Aceita {date: valor} ou uma grade (linhas de valores).

        Heatmap({date(2024, 1, 1): 3, date(2024, 1, 2): 7}, colors=("$surface", "$success"))
    """

    __slots__ = ("colors", "grid")

    def __init__(self, values: HeatValues, *, colors: Sequence[str] = ("$surface", "$success"), **layout) -> None:
        super().__init__(**layout)
        if not colors:
            raise ValueError("Heatmap: passe pelo menos uma cor")
        rows = (_grid_from_days(values) if values else ()) if isinstance(values, Mapping) else values
        grid: list[list[float | None]] = [list(r) for r in rows]
        if any(v is not None and v < 0 for r in grid for v in r):
            raise ValueError("Heatmap: valores não podem ser negativos")
        self.grid, self.colors = grid, gradient(colors, LEVELS)

    def _level(self, value: float, top: float) -> int:
        return 0 if value <= 0 or top <= 0 else max(1, math.ceil(value / top * (LEVELS - 1)))

    def _measure(self, max_w: int) -> tuple[int, int]:
        cols = max((len(r) for r in self.grid), default=0)
        return min(max_w, max(0, cols * CELL_WIDTH - 1)), len(self.grid)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        top = max((v for r in self.grid for v in r if v is not None), default=0)
        for r, values in enumerate(self.grid[: rect.h]):
            for c, value in enumerate(values):
                if value is not None:
                    color = self.colors[self._level(value, top)]
                    buf.put(rect.x + c * CELL_WIDTH, rect.y + r, CELL, Style(fg=color).cell, rect)
