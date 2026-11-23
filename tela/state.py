"""Ajudas para model imutável: classe base com `.set()`, operações em tuplas e anel de foco."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, TypeVar

from .keys import Paste, edit, edit_area

try:
    from typing import dataclass_transform
except ImportError:  # Python 3.10
    def dataclass_transform(**_kw):  # type: ignore[no-redef]
        return lambda cls: cls

T = TypeVar("T")
M = TypeVar("M", bound="Model")


@dataclass_transform(frozen_default=True)
class Model:
    """Base para o estado do app: subclasses viram dataclasses congeladas.

        class Todos(Model):
            items: tuple[str, ...] = ()
            selected: int = 0

        m.set(selected=2)     # cópia com o campo trocado
    """

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        dataclass(frozen=True)(cls)

    def set(self: M, **changes: Any) -> M:  # noqa: PYI019 (typing.Self só existe no 3.11+)
        return replace(self, **changes)  # type: ignore[type-var]


def clamp(value: int, low: int, high: int) -> int:
    """Limita a [low, high]; com high < low devolve low (lista vazia)."""
    return max(low, min(value, high))


def set_at(items: tuple[T, ...], i: int, value: T) -> tuple[T, ...]:
    return items[:i] + (value,) + items[i + 1 :]


def remove_at(items: tuple[T, ...], i: int) -> tuple[T, ...]:
    return items[:i] + items[i + 1 :]


def insert_at(items: tuple[T, ...], i: int, value: T) -> tuple[T, ...]:
    return items[:i] + (value,) + items[i:]


def move(items: tuple[T, ...], i: int, delta: int) -> tuple[tuple[T, ...], int]:
    """Move o item i por `delta` posições. Devolve (itens, novo índice)."""
    j = clamp(i + delta, 0, len(items) - 1)
    if i == j:
        return items, i
    item = items[i]
    return insert_at(remove_at(items, i), j, item), j


@dataclass(frozen=True, slots=True)
class FocusRing:
    """Qual widget tem o foco. `tab`/`shift+tab` viram `.next()`/`.prev()`.

        focus = FocusRing(("lista", "busca"))
        focus.current == "lista"; focus.next().current == "busca"
    """

    names: Sequence[str]
    index: int = 0

    def __post_init__(self) -> None:
        if not self.names:
            raise ValueError("FocusRing precisa de pelo menos um nome")

    @property
    def current(self) -> str:
        return self.names[self.index]

    def __eq__(self, other: object) -> bool:
        if isinstance(other, str):
            return self.current == other
        if isinstance(other, FocusRing):
            return tuple(self.names) == tuple(other.names) and self.index == other.index
        return NotImplemented

    def __hash__(self) -> int:
        return hash((tuple(self.names), self.index))

    def next(self) -> FocusRing:
        return replace(self, index=(self.index + 1) % len(self.names))

    def prev(self) -> FocusRing:
        return replace(self, index=(self.index - 1) % len(self.names))

    def to(self, name: str) -> FocusRing:
        if name not in self.names:
            raise ValueError(f"foco desconhecido: {name!r} (opções: {', '.join(self.names)})")
        return replace(self, index=list(self.names).index(name))


# ---------------------------------------------------------------- estado de widgets

_PAGE = 10


class Field(Model):
    """Texto editável com cursor. `multiline=True` para TextArea.

        nome = Field()                 # no model
        m.set(nome=m.nome.handle(key)) # no update
        Input(m.nome)                  # na view (Input e TextArea aceitam Field)
    """

    value: str = ""
    cursor: int = -1  # -1: fim do texto
    multiline: bool = False
    max_length: int | None = None
    allowed: str | None = None  # regex de UM caractere aceito, ex.: r"[0-9]" (só números)

    def __post_init__(self) -> None:
        if self.cursor < 0 or self.cursor > len(self.value):
            object.__setattr__(self, "cursor", len(self.value))

    @property
    def text(self) -> str:
        return self.value

    def paste(self, text: str) -> Field:
        """Insere texto colado no cursor (campo de uma linha: quebras viram espaço)."""
        if not self.multiline:
            text = " ".join(text.splitlines())
        if self.allowed is not None:
            text = "".join(ch for ch in text if re.fullmatch(self.allowed, ch))
        if self.max_length is not None:
            text = text[: max(0, self.max_length - len(self.value))]
        return self.set(value=self.value[: self.cursor] + text + self.value[self.cursor :],
                        cursor=self.cursor + len(text))

    def handle(self, key) -> Field:
        if isinstance(key, Paste):
            return self.paste(key.text)
        k = key.name
        if len(k) == 1:
            if self.max_length is not None and len(self.value) >= self.max_length:
                return self
            if self.allowed is not None and not re.fullmatch(self.allowed, k):
                return self
        value, cursor = (edit_area if self.multiline else edit)(self.value, self.cursor, key)
        return self.set(value=value, cursor=cursor)

    def clear(self) -> Field:
        return self.set(value="", cursor=0)

    def handles(self, key) -> bool:
        """True se a tecla edita o texto (para decidir se ela é do campo ou de um atalho)."""
        if isinstance(key, Paste):
            return True
        k = key.name
        return len(k) == 1 or k in ("backspace", "delete", "left", "right", "home", "end", "ctrl+a", "ctrl+e",
                                    "ctrl+u", "ctrl+w") or (self.multiline and k in ("enter", "up", "down", "tab"))


class Selection(Model):
    """Índice selecionado numa lista de `count` itens. Trata ↑/↓, j/k, home/end e pgup/pgdn.

        sel = Selection(count=len(itens))
        m.set(sel=m.sel.handle(key))
        ListView(itens, m.sel.index)
    """

    index: int = 0
    count: int = 0
    wrap: bool = False

    def move(self, delta: int) -> Selection:
        if self.count <= 0:
            return self.set(index=0)
        if self.wrap:
            return self.set(index=(self.index + delta) % self.count)
        return self.set(index=clamp(self.index + delta, 0, self.count - 1))

    def to(self, index: int) -> Selection:
        return self.set(index=clamp(index, 0, max(0, self.count - 1)))

    def resize(self, count: int) -> Selection:
        return self.set(count=count, index=clamp(self.index, 0, max(0, count - 1)))

    def handle(self, key) -> Selection:
        step = {"up": -1, "k": -1, "down": 1, "j": 1, "pgup": -_PAGE, "pgdn": _PAGE}.get(key.name)
        if step is not None:
            return self.move(step)
        if key.name == "home":
            return self.to(0)
        if key.name == "end":
            return self.to(self.count - 1)
        return self

    def handles(self, key) -> bool:
        return key.name in ("up", "k", "down", "j", "pgup", "pgdn", "home", "end")


def approach(value: float, target: float, rate: float = 0.2, epsilon: float = 0.001) -> float:
    """Anda uma fração do caminho até `target` (animação suave a cada tick)."""
    if abs(target - value) < epsilon:
        return target
    return value + (target - value) * rate
