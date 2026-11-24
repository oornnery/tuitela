"""`Update`: builds the update function with decorators, instead of a giant `match`.

    update = Update()

    @update.on(Tick)
    def tick(m): ...

    @update.on(Click, target="save")
    def save(m): ...

    @update.on(Click, target=("todos", int))      # types match by isinstance
    def clicked(m, msg): ...                       # (m) or (m, msg)

    @update.key("up", "k", help="up")
    def up(m): ...

    @update.on(Key, when=lambda m: m.typing)      # `when` looks at the model
    def type_key(m, msg): ...

    App(Model(), update, view)                     # Update is callable: update(m, msg)
    update.help()                                  # footer with the shortcuts (help=...)

The first matching handler wins; if it returns None, the message moves on to the next one.
With no handler, the model comes back unchanged.
`update.include(other)` adds another Update (useful to split by screen).

Widget state and sub-models without a hand-written handler:

    update.bind("name")                            # Field/Selection/TagsState handle their own keys
    update.bind("city", args=lambda m: (CITIES,))  # Suggest receives the items
    update.focus("focus")                          # tab/shift+tab and a click on the id move a Focus
    update.mount(lambda m: m.list, lambda m, s: m.set(list=s), list_update)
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
_INPUT = (Key, Paste, Click, MouseMove, Release, Scroll)  # what `bind` offers to the state
UNHANDLED = object()  # returned by `dispatch` when no handler matched
_MIN_ARGS_WITH_MSG = 2  # handler (model, msg) instead of (model)


def _arity(fn: Handler) -> int:
    try:
        return len([p for p in inspect.signature(fn).parameters.values()
                    if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return 1


def matches(value: Any, pattern: Any) -> bool:
    """Match a value against a pattern: type (isinstance), tuple (item by item), function (predicate) or equality."""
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
    """Shortcut: keys, action and help text (None hides it from the footer)."""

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
        raise ValueError(f"{method}: pass the name of the model field, e.g. {method}(\"search\")")


class Update:
    def __init__(self) -> None:
        self._rules: list[Rule] = []
        self._keys: list[KeyRule] = []
        self._included: list[Update] = []
        self._fallback: Rule | None = None

    # ------------------------------------------------------------ registration

    def on(self, kind: type | tuple[type, ...], *, when: When | None = None,
           **attrs: Any) -> Callable[[Handler], Handler]:
        """Handler for messages of type `kind` whose attributes match `attrs`."""

        def deco(fn: Handler) -> Handler:
            self._rules.append(Rule(kind, tuple(attrs.items()), when, fn, _arity(fn) >= _MIN_ARGS_WITH_MSG))
            return fn

        return deco

    def key(self, *keys: str, help: str | None = None, when: When | None = None) -> Callable[[Handler], Handler]:
        """Keyboard shortcut. Shows in `help()` when it has `help`. The action receives (model) or (model, key)."""
        if not keys:
            raise ValueError("key needs at least one key")
        names = key_names(keys)
        for k in names:
            if any(k in rule.keys and rule.when is when for rule in self._keys):
                raise ValueError(f"key {k!r} already has a shortcut")

        def deco(fn: Handler) -> Handler:
            self._keys.append(KeyRule(names, fn, help, when, _arity(fn) >= _MIN_ARGS_WITH_MSG))
            return fn

        return deco

    def fallback(self, fn: Handler) -> Handler:
        """Handler for any message nothing else handled."""
        self._fallback = Rule(object, (), None, fn, _arity(fn) >= _MIN_ARGS_WITH_MSG)
        return fn

    def include(self, other: Update) -> Update:
        self._included.append(other)
        return other

    def bind(self, name: str, *, when: When | None = None,
             args: Callable[[Any], tuple] | None = None) -> None:
        """Wire keys and pastes to the state `model.<name>` (any `Handles`: Field, Selection...).

        If the state handles the key, the model comes back with the new state; otherwise the key moves on.
        `args(model)` gives extra arguments to handle/handles (`Suggest` receives the items).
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
        """Deliver messages to a sub-model with its own Update and store the result back.

        `get(model)` reads the sub-model, `set(model, sub)` returns the model with the new sub. A `(sub, cmd)`
        from the sub-update becomes `(model, cmd)`. What the sub-update does not handle moves on.
        """
        if not isinstance(sub_update, Update):
            raise ValueError(f"mount: sub_update must be an Update, not {type(sub_update).__name__}")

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
        """Move the `Focus` in `model.<name>`: `next`/`prev` walk through the names and a `Click` whose
        `target` is one of the names moves the focus there.

        With `when`, it only applies while the condition is true (e.g. when a widget that uses tab
        on its own is not focused). The keys go in as shortcuts (they come before the `on` handlers).
        The click is a plain `on` handler: it only acts if no handler registered earlier matched the same click.
        """
        _check_field("focus", name)
        self.key(*next, help=help, when=when)(lambda m: m.set(**{name: getattr(m, name).next()}))
        self.key(*prev, when=when)(lambda m: m.set(**{name: getattr(m, name).prev()}))

        def click(model: Any, msg: Click) -> Any:
            focus = getattr(model, name)
            return model.set(**{name: focus.to(msg.target)}) if msg.target in focus.names else None

        self._rules.append(Rule(Click, (), when, click, True))

    # ------------------------------------------------------------ use

    def dispatch(self, model: Any, msg: Any) -> Any:
        """Like `__call__`, but returns `UNHANDLED` if no handler handled it.

        A handler that returns None passes the message to the next one that matches.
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
        """(key, help) pairs of the shortcuts active for `model` (all of them, if model is None)."""
        pairs = [(rule.label, rule.help) for rule in self._keys
                 if rule.help and (model is None or rule.when is None or rule.when(model))]
        for other in self._included:
            pairs += other.bindings(model)
        return pairs

    def help(self, model: Any = None, **kwargs):
        return Help(self.bindings(model), **kwargs)
