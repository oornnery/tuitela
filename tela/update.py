"""`Update`: monta a função update com decoradores, no lugar de um `match` gigante.

    update = Update()

    @update.on(Tick)
    def tick(m): ...

    @update.on(Click, target="salvar")
    def salvar(m): ...

    @update.on(Click, target=("todos", int))      # tipos casam por isinstance
    def clicou(m, msg): ...                        # (m) ou (m, msg)

    @update.key("up", "k", help="sobe")
    def sobe(m): ...

    @update.on(Key, when=lambda m: m.digitando)   # `when` olha o model
    def digita(m, msg): ...

    App(Model(), update, view)                     # Update é chamável: update(m, msg)
    update.help()                                  # rodapé com os atalhos (help=...)

O primeiro handler que casa vence; se ele devolver None, a mensagem segue para o próximo.
Sem handler, o model volta sem mudar.
`update.include(outro)` junta outro Update (útil para separar por tela).
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .keymap import Keymap
from .keys import Key
from .widgets import Help

Handler = Callable[..., Any]
UNHANDLED = object()  # devolvido por `dispatch` quando nenhum handler casou


def _arity(fn: Handler) -> int:
    try:
        return len([p for p in inspect.signature(fn).parameters.values()
                    if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return 1


def matches(value: Any, pattern: Any) -> bool:
    """Casa um valor com um padrão: tipo (isinstance), tupla (item a item), função (predicado) ou igualdade."""
    if isinstance(pattern, type):
        return isinstance(value, pattern)
    if isinstance(pattern, tuple):
        return (isinstance(value, tuple) and len(value) == len(pattern)
                and all(matches(v, p) for v, p in zip(value, pattern)))
    if callable(pattern):
        return bool(pattern(value))
    return value == pattern


@dataclass(frozen=True)
class Rule:
    kind: type | tuple[type, ...]
    attrs: tuple[tuple[str, Any], ...]
    when: Callable[[Any], bool] | None
    fn: Handler
    wants_msg: bool

    def accepts(self, model: Any, msg: Any) -> bool:
        if not isinstance(msg, self.kind):
            return False
        if any(not matches(getattr(msg, name, None), pattern) for name, pattern in self.attrs):
            return False
        return self.when is None or bool(self.when(model))

    def __call__(self, model: Any, msg: Any) -> Any:
        return self.fn(model, msg) if self.wants_msg else self.fn(model)


class Update:
    def __init__(self) -> None:
        self._rules: list[Rule] = []
        self._keys: list[tuple[Keymap, Callable[[Any], bool] | None]] = []
        self._included: list[Update] = []
        self._fallback: Rule | None = None

    # ------------------------------------------------------------ registro

    def on(self, kind: type | tuple[type, ...], *, when: Callable[[Any], bool] | None = None,
           **attrs: Any) -> Callable[[Handler], Handler]:
        """Handler para mensagens do tipo `kind` cujos atributos casam com `attrs`."""

        def deco(fn: Handler) -> Handler:
            self._rules.append(Rule(kind, tuple(attrs.items()), when, fn, _arity(fn) >= 2))
            return fn

        return deco

    def key(self, *keys: str, help: str | None = None,
            when: Callable[[Any], bool] | None = None) -> Callable[[Handler], Handler]:
        """Atalho de teclado. Aparece em `help()` quando tem `help`."""
        keymap = next((km for km, w in self._keys if w is when), None)
        if keymap is None:
            keymap = Keymap()
            self._keys.append((keymap, when))
        return keymap.bind(*keys, help=help)

    def fallback(self, fn: Handler) -> Handler:
        """Handler para qualquer mensagem que nada mais tratou."""
        self._fallback = Rule(object, (), None, fn, _arity(fn) >= 2)
        return fn

    def include(self, other: Update) -> Update:
        self._included.append(other)
        return other

    # ------------------------------------------------------------ uso

    def dispatch(self, model: Any, msg: Any) -> Any:
        """Como `__call__`, mas devolve `UNHANDLED` se nenhum handler tratou.

        Um handler que devolve None passa a mensagem para o próximo que casar.
        """
        if isinstance(msg, Key):
            for keymap, when in self._keys:
                if keymap.handles(msg) and (when is None or when(model)):
                    result = keymap(model, msg)
                    if result is not None:
                        return result
        for rule in self._rules:
            if rule.accepts(model, msg):
                result = rule(model, msg)
                if result is not None:
                    return result
        for other in self._included:
            result = other.dispatch(model, msg)
            if result is not UNHANDLED:
                return result
        if self._fallback is not None:
            result = self._fallback(model, msg)
            if result is not None:
                return result
        return UNHANDLED

    def handles(self, model: Any, msg: Any) -> bool:
        return self.dispatch(model, msg) is not UNHANDLED

    def __call__(self, model: Any, msg: Any) -> Any:
        result = self.dispatch(model, msg)
        return model if result is UNHANDLED else result

    def bindings(self, model: Any = None) -> list[tuple[str, str]]:
        """Pares (tecla, ajuda) dos atalhos ativos para `model` (todos, se model for None)."""
        pairs: list[tuple[str, str]] = []
        for keymap, when in self._keys:
            if model is not None and when is not None and not when(model):
                continue
            pairs += [(b.label, b.help) for b in keymap.bindings if b.help]
        for other in self._included:
            pairs += other.bindings(model)
        return pairs

    def help(self, model: Any = None, **kwargs):
        return Help(self.bindings(model), **kwargs)

