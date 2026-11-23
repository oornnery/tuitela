"""Controles de entrada extras: Slider, Tags e Breadcrumbs."""

from __future__ import annotations

from collections.abc import Sequence

from ..core.state import Field, Model
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node
from ..render.style import Style, StyleLike
from ..render.text import str_width

# ---------------------------------------------------------------- slider


def slide(value: float, key, *, minimum: float = 0, maximum: float = 100, step: float = 1) -> float:
    """Aplica uma tecla a um valor de Slider: ←/→ (ou h/l) um passo, pgup/pgdn dez, home/end os extremos."""
    name = getattr(key, "name", None)
    delta = {"left": -step, "h": -step, "right": step, "l": step, "pgdn": -step * 10, "pgup": step * 10}.get(name)
    if delta is not None:
        return min(maximum, max(minimum, value + delta))
    if name == "home":
        return minimum
    if name == "end":
        return maximum
    return value


class Slider(Node):
    """Barra com um ponto arrastável: ━━━━●──── 42. Com `id`, cada posição é alvo: (id, valor)."""

    __slots__ = ("focused", "label", "maximum", "minimum", "value")

    def __init__(self, value: float, *, minimum: float = 0, maximum: float = 100, focused: bool = False,
                 label: bool = True, style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, **layout)
        if maximum <= minimum:
            raise ValueError("Slider: maximum precisa ser maior que minimum")
        self.value = min(maximum, max(minimum, value))
        self.minimum, self.maximum = minimum, maximum
        self.focused = focused
        self.label = label

    def _label(self) -> str:
        return f" {self.value:g}" if self.label else ""

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, 24), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        tail = max(len(f" {v:g}") for v in (self.minimum, self.maximum, self.value)) if self.label else 0
        w = max(2, rect.w - tail)
        span = self.maximum - self.minimum
        pos = round((self.value - self.minimum) / span * (w - 1))
        on = self.style if self.focused else self.style | Style(dim=True)
        buf.put(rect.x, rect.y, "━" * pos, on.cell, rect)
        buf.put(rect.x + pos, rect.y, "●", (self.style | Style(bold=True)).cell, rect)
        buf.put(rect.x + pos + 1, rect.y, "─" * (w - pos - 1), Style(fg="$border").cell, rect)
        if self.label:
            buf.put(rect.x + w, rect.y, self._label(), Style(fg="$fg" if self.focused else "$muted").cell, rect)
        if self.id is not None:
            for x in range(w):
                value = self.minimum + span * x / (w - 1)
                buf.regions.append(((self.id, round(value, 6)), Rect(rect.x + x, rect.y, 1, 1)))


# ---------------------------------------------------------------- tags


class TagsState(Model):
    """Lista de etiquetas e o texto sendo digitado. enter ou vírgula cria; ⌫ no campo vazio apaga a última."""

    tags: tuple[str, ...] = ()
    field: Field = Field()

    def handles(self, key) -> bool:
        return getattr(key, "name", None) in ("enter", ",") or self.field.handles(key)

    def handle(self, key) -> TagsState:
        name = getattr(key, "name", None)  # um Paste não tem nome: vai direto para o campo
        if name in ("enter", ","):
            text = self.field.value.strip()
            if not text or text in self.tags:
                return self.set(field=Field())
            return self.set(tags=self.tags + (text,), field=Field())
        if name == "backspace" and not self.field.value and self.tags:
            return self.set(tags=self.tags[:-1])
        return self.set(field=self.field.handle(key))

    def remove(self, index: int) -> TagsState:
        return self.set(tags=self.tags[:index] + self.tags[index + 1 :])


TAG_COLORS = ("$primary", "$secondary", "$success", "$warning")


class Tags(Node):
    """Etiquetas em fichas coloridas, seguidas do campo para digitar a próxima. Clique no × remove: (id, índice)."""

    __slots__ = ("focused", "placeholder", "state")

    def __init__(self, state: TagsState, *, focused: bool = True, placeholder: str = "nova etiqueta…",
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.state = state
        self.focused = focused
        self.placeholder = placeholder

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        x = rect.x
        for i, tag in enumerate(self.state.tags):
            chip = f" {tag} × "
            if x + str_width(chip) > rect.x + rect.w - 4:
                break
            color = TAG_COLORS[i % len(TAG_COLORS)]
            end = buf.put(x, rect.y, chip, Style(fg="$bg", bg=color).cell, rect)
            if self.id is not None:
                buf.regions.append(((self.id, i), Rect(end - 3, rect.y, 3, 1)))
            x = end + 1
        value = self.state.field.value
        if not value and not self.state.tags:
            buf.put(x, rect.y, self.placeholder, Style(fg="$muted").cell, rect)
        end = buf.put(x, rect.y, value, self.style.cell, rect)
        if self.focused:
            buf.put(end, rect.y, " ", Style(reverse=True).cell, rect)


# ---------------------------------------------------------------- breadcrumbs


class Breadcrumbs(Node):
    """Caminho navegável: início › docs › guia. Cada parte é alvo de clique: (id, índice)."""

    __slots__ = ("parts", "separator")

    def __init__(self, parts: Sequence[str], *, separator: str = " › ", style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.parts = parts
        self.separator = separator

    def _measure(self, max_w: int) -> tuple[int, int]:
        text = self.separator.join(self.parts)
        return min(max_w, str_width(text)), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        x = rect.x
        last = len(self.parts) - 1
        for i, part in enumerate(self.parts):
            st = self.style | (Style(fg="$fg", bold=True) if i == last else Style(fg="$primary"))
            end = buf.put(x, rect.y, part, st.cell, rect)
            if self.id is not None:
                buf.regions.append(((self.id, i), Rect(x, rect.y, end - x, 1)))
            x = end
            if i < last:
                x = buf.put(x, rect.y, self.separator, Style(fg="$muted").cell, rect)

