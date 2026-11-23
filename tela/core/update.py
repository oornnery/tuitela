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

Estado de widget e sub-modelos sem handler escrito à mão:

    update.bind("nome")                            # Field/Selection/TagsState tratam as próprias teclas
    update.bind("cidade", args=lambda m: (CIDADES,))   # Suggest recebe os itens
    update.focus("focus")                          # tab/shift+tab e clique no id movem um Focus
    update.mount(lambda m: m.lista, lambda m, s: m.set(lista=s), lista_update)
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..widgets.lists import Help
from .keymap import key_label, key_names
from .keys import Click, Key, MouseMove, Paste, Release, Scroll

Handler = Callable[..., Any]
When = Callable[[Any], bool]
_INPUT = (Key, Paste, Click, MouseMove, Release, Scroll)  # o que `bind` oferece ao estado
UNHANDLED = object()  # devolvido por `dispatch` quando nenhum handler casou
_MIN_ARGS_WITH_MSG = 2  # handler (model, msg) em vez de (model)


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
                and all(matches(v, p) for v, p in zip(value, pattern, strict=True)))
    if callable(pattern):
        return bool(pattern(value))
    return value == pattern


@dataclass(frozen=True)
class Rule:
    kind: type | tuple[type, ...]
    attrs: tuple[tuple[str, Any], ...]
    when: When | None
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


@dataclass(frozen=True)
class KeyRule:
    """Atalho: teclas, ação e o texto da ajuda (None esconde do rodapé)."""

    keys: tuple[str, ...]
    fn: Handler
    help: str | None
    when: When | None
    wants_msg: bool

    @property
    def label(self) -> str:
        return key_label(self.keys)

    def accepts(self, model: Any, key: Key) -> bool:
        return key.name in self.keys and (self.when is None or bool(self.when(model)))

    def __call__(self, model: Any, key: Key) -> Any:
        return self.fn(model, key) if self.wants_msg else self.fn(model)


def _check_field(method: str, name: str) -> None:
    if not isinstance(name, str) or not name:
        raise ValueError(f"{method}: passe o nome do campo do model, ex.: {method}(\"busca\")")


class Update:
    def __init__(self) -> None:
        self._rules: list[Rule] = []
        self._keys: list[KeyRule] = []
        self._included: list[Update] = []
        self._fallback: Rule | None = None

    # ------------------------------------------------------------ registro

    def on(self, kind: type | tuple[type, ...], *, when: When | None = None,
           **attrs: Any) -> Callable[[Handler], Handler]:
        """Handler para mensagens do tipo `kind` cujos atributos casam com `attrs`."""

        def deco(fn: Handler) -> Handler:
            self._rules.append(Rule(kind, tuple(attrs.items()), when, fn, _arity(fn) >= _MIN_ARGS_WITH_MSG))
            return fn

        return deco

    def key(self, *keys: str, help: str | None = None, when: When | None = None) -> Callable[[Handler], Handler]:
        """Atalho de teclado. Aparece em `help()` quando tem `help`. A ação recebe (model) ou (model, key)."""
        if not keys:
            raise ValueError("key precisa de pelo menos uma tecla")
        names = key_names(keys)
        for k in names:
            if any(k in rule.keys and rule.when is when for rule in self._keys):
                raise ValueError(f"tecla {k!r} já tem atalho")

        def deco(fn: Handler) -> Handler:
            self._keys.append(KeyRule(names, fn, help, when, _arity(fn) >= _MIN_ARGS_WITH_MSG))
            return fn

        return deco

    def fallback(self, fn: Handler) -> Handler:
        """Handler para qualquer mensagem que nada mais tratou."""
        self._fallback = Rule(object, (), None, fn, _arity(fn) >= _MIN_ARGS_WITH_MSG)
        return fn

    def include(self, other: Update) -> Update:
        self._included.append(other)
        return other

    def bind(self, name: str, *, when: When | None = None,
             args: Callable[[Any], tuple] | None = None) -> None:
        """Liga teclas e colagens ao estado `model.<name>` (qualquer `Handles`: Field, Selection...).

        Se o estado trata a tecla, o model volta com o estado novo; senão a tecla segue adiante.
        `args(model)` dá argumentos extras para handle/handles (o `Suggest` recebe os itens).
        """
        _check_field("bind", name)

        def handler(model: Any, msg: Any) -> Any:
            state = getattr(model, name)
            extra = tuple(args(model)) if args is not None else ()
            if not state.handles(msg, *extra):
                return None
            return model.set(**{name: state.handle(msg, *extra)})

        self._rules.append(Rule(_INPUT, (), when, handler, True))

    def mount(self, get: Callable[[Any], Any], set: Callable[[Any, Any], Any], sub_update: Update, *,
              when: When | None = None) -> None:
        """Entrega as mensagens a um sub-model com Update próprio e guarda o resultado de volta.

        `get(model)` lê o sub-model, `set(model, sub)` devolve o model com o sub novo. Um `(sub, cmd)`
        do sub-update vira `(model, cmd)`. O que o sub-update não trata segue adiante.
        """
        if not isinstance(sub_update, Update):
            raise ValueError(f"mount: sub_update precisa ser um Update, não {type(sub_update).__name__}")

        def handler(model: Any, msg: Any) -> Any:
            result = sub_update.dispatch(get(model), msg)
            if result is UNHANDLED:
                return None
            if isinstance(result, tuple):
                sub, cmd = result
                return set(model, sub), cmd
            return set(model, result)

        self._rules.append(Rule(object, (), when, handler, True))

    def focus(self, name: str, *, next: tuple[str, ...] = ("tab",), prev: tuple[str, ...] = ("shift+tab",),
              help: str | None = None, when: When | None = None) -> None:
        """Move o `Focus` em `model.<name>`: `next`/`prev` andam pelos nomes e um `Click` cujo
        `target` é um dos nomes leva o foco para lá.

        Com `when`, só vale enquanto a condição for verdadeira (ex.: quando um widget que usa tab
        por conta própria não está em foco). As teclas entram como atalhos (vêm antes dos handlers `on`).
        O clique é um handler `on` comum: só age se nenhum handler registrado antes casou com o mesmo clique.
        """
        _check_field("focus", name)
        self.key(*next, help=help, when=when)(lambda m: m.set(**{name: getattr(m, name).next()}))
        self.key(*prev, when=when)(lambda m: m.set(**{name: getattr(m, name).prev()}))

        def click(model: Any, msg: Click) -> Any:
            focus = getattr(model, name)
            return model.set(**{name: focus.to(msg.target)}) if msg.target in focus.names else None

        self._rules.append(Rule(Click, (), when, click, True))

    # ------------------------------------------------------------ uso

    def dispatch(self, model: Any, msg: Any) -> Any:
        """Como `__call__`, mas devolve `UNHANDLED` se nenhum handler tratou.

        Um handler que devolve None passa a mensagem para o próximo que casar.
        """
        if isinstance(msg, Key):
            for key_rule in self._keys:
                if key_rule.accepts(model, msg):
                    result = key_rule(model, msg)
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
        pairs = [(rule.label, rule.help) for rule in self._keys
                 if rule.help and (model is None or rule.when is None or rule.when(model))]
        for other in self._included:
            pairs += other.bindings(model)
        return pairs

    def help(self, model: Any = None, **kwargs):
        return Help(self.bindings(model), **kwargs)
