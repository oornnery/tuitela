"""Atalhos declarativos. O mesmo keymap trata as teclas e gera o rodapé de ajuda.

    keys = Keymap()

    @keys.bind("up", "k", help="sobe")
    def up(m):
        return m.set(selected=m.selected - 1)

    keys.bind("q", help="sai")(quit)

    def update(m, msg):
        return keys(m, msg)          # tecla sem atalho: devolve m sem mudar
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .keys import Key
from .widgets import Help

Action = Callable[..., Any]

KEY_LABELS = {
    " ": "espaço", "up": "↑", "down": "↓", "left": "←", "right": "→", "enter": "enter",
    "esc": "esc", "tab": "tab", "shift+tab": "⇧tab", "backspace": "⌫", "pgup": "pgup", "pgdn": "pgdn",
}
_ALIASES = {"space": " ", "escape": "esc", "return": "enter"}


@dataclass(frozen=True, slots=True)
class Binding:
    keys: tuple[str, ...]
    action: Action
    help: str | None
    wants_key: bool

    @property
    def label(self) -> str:
        return "/".join(KEY_LABELS.get(k, k) for k in self.keys)

    def __call__(self, model: Any, key: Key) -> Any:
        return self.action(model, key) if self.wants_key else self.action(model)


def _wants_key(fn: Action) -> bool:
    try:
        params = [p for p in inspect.signature(fn).parameters.values()
                  if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    except (TypeError, ValueError):
        return False
    return len(params) >= 2


class Keymap:
    """Tabela tecla -> ação. Uma ação recebe `(model)` ou `(model, key)` e devolve o novo model
    (ou `(model, cmd)`). `help=None` esconde o atalho da ajuda."""

    def __init__(self) -> None:
        self._bindings: list[Binding] = []
        self._by_key: dict[str, Binding] = {}
        self._default: Binding | None = None

    def bind(self, *keys: str, help: str | None = None) -> Callable[[Action], Action]:
        if not keys:
            raise ValueError("bind precisa de pelo menos uma tecla")
        names = tuple(_ALIASES.get(k, k) for k in keys)

        def deco(fn: Action) -> Action:
            b = Binding(names, fn, help, _wants_key(fn))
            for k in names:
                if k in self._by_key:
                    raise ValueError(f"tecla {k!r} já tem atalho")
                self._by_key[k] = b
            self._bindings.append(b)
            return fn

        return deco

    def default(self, fn: Action) -> Action:
        """Ação para teclas sem atalho (ex.: digitar num campo). Recebe (model, key)."""
        self._default = Binding((), fn, None, True)
        return fn

    def handles(self, key: Key) -> bool:
        return key.name in self._by_key

    @property
    def bindings(self) -> tuple[Binding, ...]:
        return tuple(self._bindings)

    def __call__(self, model: Any, msg: Any) -> Any:
        if not isinstance(msg, Key):
            return model
        b = self._by_key.get(msg.name) or self._default
        return b(model, msg) if b else model

    def help(self, **kwargs):
        """Nó com os atalhos visíveis ("↑/k sobe · q sai")."""
        return Help(self, **kwargs)
