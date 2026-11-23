"""Indicadores: Progress, Sparkline, BarChart e spinner."""

from __future__ import annotations

from collections.abc import Sequence

from ..render.anim import gradient as make_gradient
from ..render.buffer import Buffer
from ..render.node import Node, Rect, Text
from ..render.style import Style, StyleLike
from ..render.text import str_width, truncate

BLOCKS = "▁▂▃▄▅▆▇█"
SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


class Progress(Node):
    """Barra de progresso (0.0 a 1.0). `label=True` mostra a porcentagem ao lado.
    `gradient=("$primary", "$success")` pinta a parte cheia em degradê."""

    __slots__ = ("empty", "fill", "gradient", "label", "ratio")

    def __init__(self, ratio: float, *, style: StyleLike = "$primary", label: bool = False,
                 fill: str = "━", empty: str = "─", gradient: Sequence[str] | None = None, **layout) -> None:
        super().__init__(style, **layout)
        self.ratio = min(1.0, max(0.0, ratio))
        self.label = label
        self.fill = fill
        self.empty = empty
        self.gradient = gradient

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, 20), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        w = rect.w - (5 if self.label else 0)
        n = round(max(0, w) * self.ratio)
        if self.gradient:
            for i, color in enumerate(make_gradient(self.gradient, max(1, w))[:n]):
                buf.put(rect.x + i, rect.y, self.fill, Style(fg=color).cell, rect)
        else:
            buf.put(rect.x, rect.y, self.fill * n, self.style.cell, rect)
        buf.put(rect.x + n, rect.y, self.empty * (w - n), Style(fg="$border").cell, rect)
        if self.label:
            buf.put(rect.x + w + 1, rect.y, f"{self.ratio:4.0%}", Style(fg="$muted").cell, rect)


class Sparkline(Node):
    """Minigráfico ▁▂▅▇ dos valores mais recentes que cabem na largura."""

    __slots__ = ("maximum", "values")

    def __init__(self, values: Sequence[float], *, maximum: float | None = None,
                 style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, **layout)
        self.values = values
        self.maximum = maximum

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, len(self.values)), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        vals = list(self.values)[-rect.w :]
        top = self.maximum if self.maximum is not None else max(vals, default=0)
        if top <= 0:
            line = BLOCKS[0] * len(vals)
        else:
            line = "".join(BLOCKS[min(7, max(0, int(v / top * 7.999)))] for v in vals)
        buf.put(rect.x, rect.y, line, self.style.cell, rect)


class BarChart(Node):
    """Barras horizontais: [("cpu", 0.7), ("mem", 0.4)]."""

    __slots__ = ("items", "maximum")

    def __init__(self, items: Sequence[tuple[str, float]], *, maximum: float | None = None,
                 style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, **layout)
        self.items = items
        self.maximum = maximum

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, len(self.items)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        label_w = min(max((str_width(k) for k, _ in self.items), default=0), rect.w // 3)
        top = self.maximum if self.maximum is not None else max((v for _, v in self.items), default=0)
        bar_w = max(0, rect.w - label_w - 8)
        muted = Style(fg="$muted").cell
        for i, (k, v) in enumerate(self.items[: rect.h]):
            y = rect.y + i
            buf.put(rect.x, y, truncate(k, label_w), muted, rect)
            eighths = round(bar_w * 8 * (v / top)) if top > 0 else 0
            bar = "█" * (eighths // 8) + (BLOCKS[eighths % 8 - 1] if eighths % 8 else "")
            x = buf.put(rect.x + label_w + 1, y, bar, self.style.cell, rect)
            buf.put(x + 1, y, f"{v:g}", muted, rect)


class Spinner(Text):
    """Um quadro da animação de espera: passe um contador que cresce (ex.: `m.frame`)."""

    __slots__ = ()

    def __init__(self, frame: int, style: StyleLike = "$secondary", frames: str = SPINNER_FRAMES, **layout) -> None:
        super().__init__(frames[frame % len(frames)], style=style, wrap=False, **layout)


spinner = Spinner  # atalho em minúsculas
