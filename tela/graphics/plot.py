"""Plot: gráfico com eixos, marcas "redondas" (1/2/5 x 10^n), título e legenda.

    Plot(title="cpu").line(xs, ys, color="$primary", label="cpu").scatter(xs2, ys2, color="$warning")
    Plot().bars([3, 5, 2], ["seg", "ter", "qua"])
    Plot().histogram(latencias, bins=12)

Linhas, pontos e degraus usam o Canvas braille; barras usam blocos de oitavos (▁▂▃▄▅▆▇█).
Cada método devolve um Plot novo. Séries vazias, um ponto só e séries constantes funcionam.
"""

from __future__ import annotations

import copy
import itertools
import math
from collections.abc import Sequence
from typing import NamedTuple

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node
from ..render.style import Color, Style, cell_style, check_color
from ..render.text import str_width
from ..widgets.charts import BLOCKS
from .canvas import Canvas, line_points

PLOT_HEIGHT = 12
AXIS_ROWS = 2  # linha do eixo x + rótulos
ROWS_PER_TICK = 3
COLS_PER_TICK = 10
NICE_MULTIPLES = (1, 2, 5, 10)
EPS = 1e-9
CONSTANT_PAD = 0.1  # margem de uma série constante, como fração do valor
BAR_FILL = 0.8  # fração da faixa de cada categoria ocupada pela barra
SLOT = 0.5  # meia faixa de uma categoria
EIGHTHS = 8
FULL_BLOCK = "█"
LEGEND_MARK = "━"
OVERSHOOT = 4  # retas que saem do gráfico são presas a 4 larguras da borda
DEFAULT_RANGE = (0.0, 1.0)


class Series(NamedTuple):
    """Uma série do Plot. Barras: (x inicial, x final, altura); `ticks` são rótulos categóricos do eixo x."""

    kind: str
    points: tuple[tuple[float, float], ...] = ()
    bars: tuple[tuple[float, float, float], ...] = ()
    color: Color = "$primary"
    label: str = ""
    ticks: tuple[tuple[float, str], ...] = ()


def nice_step(span: float, count: int) -> float:
    """Passo 1, 2 ou 5 x 10^n que divide `span` em no máximo ~`count` partes."""
    raw = span / max(1, count)
    if raw <= 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(raw))
    return next(m * mag for m in NICE_MULTIPLES if m * mag >= raw * (1 - EPS))


def nice_ticks(lo: float, hi: float, step: float) -> tuple[float, ...]:
    """Múltiplos de `step` dentro de [lo, hi]."""
    first, last = math.ceil(lo / step - EPS), math.floor(hi / step + EPS)
    return tuple(round(k * step, 12) for k in range(first, last + 1))


def _span(values: Sequence[float]) -> tuple[float, float]:
    if not values:
        return DEFAULT_RANGE
    lo, hi = min(values), max(values)
    if hi - lo < EPS:
        pad = abs(lo) * CONSTANT_PAD or 1.0
        return lo - pad, hi + pad
    return lo, hi


def _fmt(value: float, step: float) -> str:
    decimals = max(0, -math.floor(math.log10(step) + EPS))
    return f"{round(value, decimals) + 0.0:.{decimals}f}"


def _numbers(values: Sequence[float], who: str) -> tuple[float, ...]:
    out = tuple(float(v) for v in values)
    if not all(math.isfinite(v) for v in out):
        raise ValueError(f"Plot.{who}: os valores precisam ser finitos (sem nan/inf)")
    return out


def _check_lim(lim: tuple[float, float] | None, name: str) -> tuple[float, float] | None:
    if lim is None:
        return None
    if len(lim) != 2 or not lim[0] < lim[1]:
        raise ValueError(f"Plot: {name} precisa ser (mínimo, máximo) com mínimo < máximo (recebi {lim!r})")
    return float(lim[0]), float(lim[1])


def _position(v: float, lo: float, hi: float, size: int) -> int:
    """Índice (0..size-1) de `v` numa escala de lo a hi, preso perto da área."""
    raw = round((v - lo) / (hi - lo) * (size - 1))
    return max(-OVERSHOOT * size, min((OVERSHOOT + 1) * size, raw))  # shortcut: prende em vez de recortar a reta


class Plot(Node):
    """Gráfico com eixos e marcas redondas; linhas/pontos/degraus em braille e barras em oitavos.

        Plot(title="cpu").line(xs, ys, label="cpu").scatter(xs, picos, color="$warning")
    """

    __slots__ = ("legend", "series", "title", "xlim", "ylim")

    def __init__(self, title: str = "", *, xlim: tuple[float, float] | None = None,
                 ylim: tuple[float, float] | None = None, legend: bool = True, **layout) -> None:
        super().__init__(**layout)
        self.title, self.legend = title, legend
        self.xlim, self.ylim = _check_lim(xlim, "xlim"), _check_lim(ylim, "ylim")
        self.series: tuple[Series, ...] = ()

    def _add(self, series: Series) -> Plot:
        check_color(series.color)
        new = copy.copy(self)
        new.series = (*self.series, series)
        return new

    def _xy(self, kind: str, xs, ys, color: Color, label: str) -> Plot:
        if ys is None:
            xs, ys = range(len(xs)), xs
        xs, ys = _numbers(xs, kind), _numbers(ys, kind)
        if len(xs) != len(ys):
            raise ValueError(f"Plot.{kind}: xs e ys precisam ter o mesmo tamanho ({len(xs)} e {len(ys)})")
        return self._add(Series(kind, tuple(zip(xs, ys, strict=True)), color=color, label=label))

    def line(self, xs: Sequence[float], ys: Sequence[float] | None = None, *, color: Color = "$primary",
             label: str = "") -> Plot:
        """Linha ligando os pontos; sem `ys`, `xs` são os valores e o x é o índice."""
        return self._xy("line", xs, ys, color, label)

    def scatter(self, xs: Sequence[float], ys: Sequence[float] | None = None, *, color: Color = "$primary",
                label: str = "") -> Plot:
        return self._xy("scatter", xs, ys, color, label)

    def step(self, xs: Sequence[float], ys: Sequence[float] | None = None, *, color: Color = "$primary",
             label: str = "") -> Plot:
        """Degraus: cada valor vale até o próximo x."""
        return self._xy("step", xs, ys, color, label)

    def bars(self, values: Sequence[float], labels: Sequence[str] | None = None, *, color: Color = "$primary",
             label: str = "") -> Plot:
        """Barras verticais, uma por categoria (x = 0, 1, 2...)."""
        heights = _numbers(values, "bars")
        names = tuple(labels) if labels is not None else tuple(str(i) for i in range(len(heights)))
        if len(names) != len(heights):
            raise ValueError(f"Plot.bars: {len(heights)} valores e {len(names)} rótulos")
        if any(h < 0 for h in heights):
            raise ValueError("Plot.bars: os valores precisam ser >= 0")
        half = BAR_FILL / 2
        bars = tuple((i - half, i + half, h) for i, h in enumerate(heights))
        return self._add(Series("bars", bars=bars, color=color, label=label, ticks=tuple(enumerate(names))))

    def histogram(self, values: Sequence[float], bins: int = 10, *, color: Color = "$primary",
                  label: str = "") -> Plot:
        """Histograma com `bins` faixas iguais entre o menor e o maior valor."""
        if not isinstance(bins, int) or bins < 1:
            raise ValueError(f"Plot.histogram: bins precisa ser um inteiro >= 1 (recebi {bins!r})")
        data = _numbers(values, "histogram")
        if not data:
            return self._add(Series("bars", color=color, label=label))
        lo, hi = min(data), max(data)
        width = (hi - lo) / bins or 1.0
        counts = [0] * bins
        for v in data:
            counts[min(bins - 1, int((v - lo) / width))] += 1
        bars = tuple((lo + i * width, lo + (i + 1) * width, c) for i, c in enumerate(counts))
        return self._add(Series("bars", bars=bars, color=color, label=label))

    # ------------------------------------------------------------ escalas

    def _x_range(self) -> tuple[float, float]:
        if self.xlim:
            return self.xlim
        xs = [x for s in self.series for x, _ in s.points]
        xs += [e for s in self.series for x0, x1, _ in s.bars for e in (x0, x1)]
        xs += [e for s in self.series for t, _ in s.ticks for e in (t - SLOT, t + SLOT)]
        return _span(xs)

    def _y_axis(self, rows: int) -> tuple[float, float, float]:
        """(mínimo, máximo, passo) do eixo y; sem ylim, os limites são arredondados ao passo."""
        count = max(1, rows // ROWS_PER_TICK)
        if self.ylim:
            lo, hi = self.ylim
            return lo, hi, nice_step(hi - lo, count)
        ys = [y for s in self.series for _, y in s.points] + [h for s in self.series for *_, h in s.bars]
        if any(s.kind == "bars" for s in self.series):
            ys.append(0.0)
        lo, hi = _span(ys)
        step = nice_step(hi - lo, count)
        return math.floor(lo / step + EPS) * step, math.ceil(hi / step - EPS) * step, step

    def _x_marks(self, lo: float, hi: float, cols: int) -> dict[int, str]:
        ticks = [t for s in self.series for t in s.ticks]
        if ticks:
            return {_position(t, lo, hi, cols): name for t, name in ticks if lo <= t <= hi}
        step = nice_step(hi - lo, max(1, cols // COLS_PER_TICK))
        return {_position(t, lo, hi, cols): _fmt(t, step) for t in nice_ticks(lo, hi, step)}

    # ------------------------------------------------------------ desenho

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, PLOT_HEIGHT

    def _legend_items(self) -> list[tuple[str, Color]]:
        return [(s.label, s.color) for s in self.series if s.label] if self.legend else []

    def _render(self, buf: Buffer, rect: Rect) -> None:
        top = rect.y
        if self.title:
            x = rect.x + max(0, (rect.w - str_width(self.title)) // 2)
            buf.put(x, top, self.title, Style(bold=True).cell, rect)
            top += 1
        legend = self._legend_items()
        rows = rect.y + rect.h - top - AXIS_ROWS - (1 if legend else 0)
        if rows < 1:
            return
        ylo, yhi, ystep = self._y_axis(rows)
        labels = {_position(t, yhi, ylo, rows): _fmt(t, ystep) for t in nice_ticks(ylo, yhi, ystep)}
        label_w = max((len(v) for v in labels.values()), default=0)
        area = Rect(rect.x + label_w + 1, top, rect.w - label_w - 1, rows)
        if area.w < 2:
            return
        xlo, xhi = self._x_range()
        self._draw_y_axis(buf, rect, area, labels)
        self._draw_x_axis(buf, rect, area, self._x_marks(xlo, xhi, area.w))
        self._draw_bars(buf, area, (xlo, xhi), (ylo, yhi))
        self._draw_lines(buf, area, (xlo, xhi), (ylo, yhi))
        if legend:
            self._draw_legend(buf, rect, area.x, legend)

    def _draw_y_axis(self, buf: Buffer, rect: Rect, area: Rect, labels: dict[int, str]) -> None:
        muted = Style(fg="$muted").cell
        width = area.x - rect.x - 1
        for r in range(area.h):
            label = labels.get(r)
            text = label.rjust(width) + "┤" if label is not None else " " * width + "│"
            buf.put(rect.x, area.y + r, text, muted, rect)

    def _draw_x_axis(self, buf: Buffer, rect: Rect, area: Rect, marks: dict[int, str]) -> None:
        muted = Style(fg="$muted").cell
        y = area.y + area.h
        buf.put(area.x - 1, y, "└" + "".join("┬" if c in marks else "─" for c in range(area.w)), muted, rect)
        for c, label in marks.items():
            x = min(max(rect.x, area.x + c - str_width(label) // 2), rect.x + rect.w - str_width(label))
            buf.put(x, y + 1, label, muted, rect)

    def _draw_bars(self, buf: Buffer, area: Rect, xr: tuple[float, float], yr: tuple[float, float]) -> None:
        (xlo, xhi), (ylo, yhi) = xr, yr
        for s in self.series:
            cs = cell_style(s.color, None, 0)
            for c in range(area.w):
                xv = xlo + (c + SLOT) / area.w * (xhi - xlo)
                h = next((h for x0, x1, h in s.bars if x0 <= xv < x1), None)
                if h is None:
                    continue
                eighths = max(0, min(area.h * EIGHTHS, round((h - ylo) / (yhi - ylo) * area.h * EIGHTHS)))
                full, rest = divmod(eighths, EIGHTHS)
                for k in range(full):
                    buf.put(area.x + c, area.y + area.h - 1 - k, FULL_BLOCK, cs, area)
                if rest:
                    buf.put(area.x + c, area.y + area.h - 1 - full, BLOCKS[rest - 1], cs, area)

    def _series_points(self, s: Series, to_px) -> list[tuple[int, int]]:
        pts = [to_px(x, y) for x, y in s.points]
        if s.kind == "scatter" or len(pts) < 2:
            return pts
        if s.kind == "step":
            pts = [p for (x0, y0), (x1, _) in itertools.pairwise(pts) for p in ((x0, y0), (x1, y0))] + [pts[-1]]
        return [p for a, b in itertools.pairwise(pts) for p in line_points(*a, *b)]

    def _draw_lines(self, buf: Buffer, area: Rect, xr: tuple[float, float], yr: tuple[float, float]) -> None:
        canvas = Canvas(area.w, area.h)
        pw, ph = canvas.resolution
        (xlo, xhi), (ylo, yhi) = xr, yr

        def to_px(x: float, y: float) -> tuple[int, int]:
            return _position(x, xlo, xhi, pw), _position(y, yhi, ylo, ph)

        for s in self.series:
            if s.points:
                canvas = canvas.points(self._series_points(s, to_px), s.color)
        canvas.render(buf, area)

    def _draw_legend(self, buf: Buffer, rect: Rect, x: int, items: list[tuple[str, Color]]) -> None:
        y = rect.y + rect.h - 1
        muted = Style(fg="$muted").cell
        for label, color in items:
            x = buf.put(x, y, LEGEND_MARK + " ", cell_style(color, None, 0), rect)
            x = buf.put(x, y, label + "  ", muted, rect)
