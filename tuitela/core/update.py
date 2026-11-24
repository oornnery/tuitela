"""`Update`: builds the update function with decorators, instead of a giant `match`.

    update = Update()

    @update.on(Click, target="save")               # a node drawn with id="save" was clicked
    def save(m): ...

    @update.on(Click, target=("todos", int))      # types match by isinstance
    def clicked(m, msg): ...                       # (m) or (m, msg)

    @update.key("up", "k", help="up")
    def up(m): ...

    @update.key("c", help="clear", when="done")    # `when`/`unless`: a field or property name (truthy),
    def clear(m): ...                              # or a function of the model

    @update.every(1, when="running")               # a timer, on while `when` holds: tick(m) every second
    def tick(m): ...

    App(Model(), update, view)                     # Update is callable: update(m, msg); Footer() shows the shortcuts

The first matching handler wins; if it returns None, the message moves on to the next one.
With no handler, the model comes back unchanged.
`update.include(other)` adds another Update (useful to split by screen).

Sub-models with their own Update:

    update.mount("settings", settings_update)      # messages go to m.settings through settings_update
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Union

from .keymap import key_label, key_names
from .keys import Key

Handler = Callable[..., Any]
When = Callable[[Any], bool]
Condition = Union[str, When, None]  # a field/property name of the model, a function of it, or None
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
    given: tuple = (None, None)  # the when=/unless= as written: two rules may share a key under other conditions

    @property
    def label(self) -> str:
        return key_label(self.keys)

    def accepts(self, model: Any, key: Key) -> bool:
        return key.name in self.keys and (self.when is None or bool(self.when(model)))

    def __call__(self, model: Any, key: Key) -> Any:
        return self.fn(model, key) if self.wants_msg else self.fn(model)


def _attr_true(name: str) -> When:
    def check(model: Any) -> bool:
        return bool(getattr(model, name))

    return check


def condition(when: Condition = None, unless: Condition = None) -> When | None:
    """One predicate from `when=` and `unless=` (each a field/property name or a function of the model)."""
    yes = _attr_true(when) if isinstance(when, str) else when
    no = _attr_true(unless) if isinstance(unless, str) else unless
    if no is None:
        return yes
    if yes is None:
        def not_no(model: Any) -> bool:
            return not no(model)

        return not_no

    def both(model: Any) -> bool:
        return bool(yes(model)) and not no(model)

    return both


def describe(fn: Handler) -> str:
    """Footer label of a shortcut function: the first line of its docstring, else its name."""
    doc = (fn.__doc__ or "").strip()
    return doc.splitlines()[0] if doc else getattr(fn, "__name__", "action").replace("_", " ")


@dataclass(frozen=True)
class Timer:
    """`@update.every(seconds)`: calls `fn(model)` every `seconds` while its condition holds."""

    seconds: float
    fn: Handler
    when: When | None


def _field_getter(name: str) -> Callable[[Any], Any]:
    def get(model: Any) -> Any:
        return getattr(model, name)

    return get


def _field_setter(name: str) -> Callable[[Any, Any], Any]:
    def put(model: Any, value: Any) -> Any:
        return model.set(**{name: value})

    return put


def _check_field(method: str, name: str) -> None:
    if not isinstance(name, str) or not name:
        raise ValueError(f"{method}: pass the name of the model field, e.g. {method}(\"search\")")


class Update:
    def __init__(self) -> None:
        self._rules: list[Rule] = []
        self._keys: list[KeyRule] = []
        self._included: list[Update] = []
        self._fallback: Rule | None = None
        self._timers: list[Timer] = []

    @classmethod
    def from_keys(cls, keys: dict[str, Handler]) -> Update:
        """An Update with one shortcut per entry, `{"+": inc}`; the footer label comes from each docstring."""
        update = cls()
        for key, fn in keys.items():
            update.key(key, help=describe(fn))(fn)
        return update

    # ------------------------------------------------------------ registration

    def on(self, kind: type | tuple[type, ...], *, when: Condition = None, unless: Condition = None,
           **attrs: Any) -> Callable[[Handler], Handler]:
        """Handler for messages of type `kind` whose attributes match `attrs`."""
        check = condition(when, unless)

        def deco(fn: Handler) -> Handler:
            self._rules.append(Rule(kind, tuple(attrs.items()), check, fn, _arity(fn) >= _MIN_ARGS_WITH_MSG))
            return fn

        return deco

    def key(self, *keys: str, help: str | None = None, when: Condition = None,
            unless: Condition = None) -> Callable[[Handler], Handler]:
        """Keyboard shortcut. Shows in `help()` when it has `help`. The action receives (model) or (model, key)."""
        if not keys:
            raise ValueError("key needs at least one key")
        names = key_names(keys)
        same = (when, unless)
        for k in names:
            if any(k in rule.keys and rule.given == same for rule in self._keys):
                raise ValueError(f"key {k!r} already has a shortcut")
        check = condition(when, unless)

        def deco(fn: Handler) -> Handler:
            self._keys.append(KeyRule(names, fn, help, check, _arity(fn) >= _MIN_ARGS_WITH_MSG, same))
            return fn

        return deco

    def every(self, seconds: float, *, when: Condition = None,
              unless: Condition = None) -> Callable[[Handler], Handler]:
        """Timer: the App calls `fn(model)` every `seconds` while the condition holds (it starts and stops
        on its own as the model changes). `fn` returns the model or (model, cmd)."""
        if seconds <= 0:
            raise ValueError("every: seconds must be > 0")
        check = condition(when, unless)

        def deco(fn: Handler) -> Handler:
            self._timers.append(Timer(seconds, fn, check))
            return fn

        return deco

    def timers(self, model: Any) -> list[Timer]:
        """The timers active for `model` (the App runs them)."""
        out = [t for t in self._timers if t.when is None or t.when(model)]
        for other in self._included:
            out += other.timers(model)
        return out

    def fallback(self, fn: Handler) -> Handler:
        """Handler for any message nothing else handled."""
        self._fallback = Rule(object, (), None, fn, _arity(fn) >= _MIN_ARGS_WITH_MSG)
        return fn

    def include(self, other: Update) -> Update:
        self._included.append(other)
        return other

    def mount(self, name: str, sub_update: Update, *, when: Condition = None, unless: Condition = None) -> None:
        """Deliver messages to the sub-model `model.<name>` with its own Update and store the result back.

            update.mount("settings", settings_update)

        A `(sub, cmd)` from the sub-update becomes `(model, cmd)`. What the sub-update does not handle moves on.
        """
        _check_field("mount", name)
        get, set = _field_getter(name), _field_setter(name)
        if not isinstance(sub_update, Update):
            raise ValueError(f"mount: sub_update must be an Update, not {type(sub_update).__name__}")
        when = condition(when, unless)

        def handler(model: Any, msg: Any) -> Any:
            result = sub_update.dispatch(get(model), msg)
            if result is UNHANDLED:
                return None
            if isinstance(result, tuple):
                sub, cmd = result
                return set(model, sub), cmd
            return set(model, result)

        self._rules.append(Rule(object, (), when, handler, True))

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

    def has_shortcut(self, model: Any, key: Key) -> bool:
        """True when a shortcut (`key(...)`, here or in an included Update) is active for `key` now."""
        return any(rule.accepts(model, key) for rule in self._keys) or any(
            other.has_shortcut(model, key) for other in self._included)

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
