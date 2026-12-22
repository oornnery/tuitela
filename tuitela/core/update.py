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

    @update.key("ctrl+w", keep=True)               # kept by the app while a text field has the focus
    def close_tab(m): ...

    @update.every(1, when="running")               # a timer, on while `when` holds: tick(m) every second
    def tick(m): ...

    App(Model(), update, view)                     # Update is callable: update(m, msg); Footer() shows the shortcuts

The first matching handler wins; if it returns None, the message moves on to the next one.
With no handler, the model comes back unchanged.

Sub-models with their own Update:

    update.mount("settings", settings_update)      # m.settings gets the messages, its keys, timers and footer
    update.mount(Shell.path, Shell.page_update)    # path and Update can be functions (or properties) of the model
    update.mount(other)                            # another Update on the same model (split by screen)
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import chain
from typing import Any, Union

from ..layout.scope import Scoped, scope_cmd
from ..render.node import key_path
from .effects import split_result
from .keymap import key_label, key_names
from .keys import Key
from .wiring import arity, get_path, set_path

Handler = Callable[..., Any]
When = Callable[[Any], bool]
Condition = Union[str, When, None]  # a field/property name of the model, a function of it, or None
UNHANDLED = object()  # returned by `dispatch` when no handler matched
_MIN_ARGS_WITH_MSG = 2  # handler (model, msg) instead of (model)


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
    keep: bool = False  # the app runs it even while the focused widget would take the key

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


@dataclass(frozen=True)
class _Within:
    """A condition of a sub-model, checked on the model that holds it at `path` (a mounted timer's `when`)."""

    when: When
    path: tuple

    def __call__(self, model: Any) -> bool:
        try:
            return bool(self.when(get_path(model, self.path)))
        except (AttributeError, IndexError, TypeError):  # the model changed shape: the sub-model is gone
            return False


@dataclass(frozen=True)
class Mount:
    """`update.mount(path, sub)`: where the sub-model is and its Update, each fixed or a function of the model."""

    path: Callable[[Any], tuple]
    update: Any  # an Update, or a function of the model that returns one
    when: When | None

    def active(self, model: Any) -> tuple[tuple, Update, Any] | None:
        """(path, Update, sub-model) when the mount applies to `model` now."""
        if self.when is not None and not self.when(model):
            return None
        path = self.path(model)
        update = self.update if isinstance(self.update, Update) else self.update(model)
        if not isinstance(update, Update):
            raise TypeError(f"mount: the function must return an Update, not {type(update).__name__}")
        return path, update, get_path(model, path)

    def scoped(self, model: Any, path: tuple, result: Any) -> Any:
        """What the sub-update returned, put back in `model`: its callbacks and focus paths work on the sub-model."""
        if not path:
            return result
        sub, cmd = split_result(result)
        model = set_path(model, path, sub)
        return model if cmd is None else (model, scope_cmd(cmd, path, sub))


def _of_model(value: Any) -> Callable[[Any], Any] | None:
    """A function of the model from a property (`Shell.page`) or a function; None for anything else."""
    if isinstance(value, property):
        return value.fget
    return value if callable(value) and not isinstance(value, Update) else None


def _root(_model: Any) -> tuple:
    return ()


def _path_of(where: Any) -> Callable[[Any], tuple]:
    if isinstance(where, tuple) and not where:
        return _root
    found = _of_model(where)
    if found is not None:
        return found
    if not isinstance(where, str) or not where:
        raise ValueError("mount: pass the name of the model field (\"settings\", \"page.form\"), or a function "
                         "of the model that returns the path")
    spelled = key_path(where)
    path = spelled if isinstance(spelled, tuple) else (spelled,)

    def fixed(_model: Any) -> tuple:
        return path

    return fixed


def _update_of(sub: Any) -> Any:
    found = sub if isinstance(sub, Update) else _of_model(sub)
    if found is None:
        raise ValueError(f"mount: pass an Update (or a function of the model that returns one), "
                         f"not {type(sub).__name__}")
    return found


class Update:
    def __init__(self) -> None:
        self._rules: list[Rule] = []
        self._keys: list[KeyRule] = []
        self._mounts: list[Mount] = []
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
            self._rules.append(Rule(kind, tuple(attrs.items()), check, fn, arity(fn) >= _MIN_ARGS_WITH_MSG))
            return fn

        return deco

    def key(self, *keys: str, help: str | None = None, when: Condition = None,
            unless: Condition = None, keep: bool = False) -> Callable[[Handler], Handler]:
        """Keyboard shortcut. Shows in `help()` when it has `help`. The action receives (model) or (model, key).
        The focused widget takes its keys first (a text field uses ctrl+w to delete a word); `keep=True` gives
        the key to this shortcut instead, while its condition holds."""
        if not keys:
            raise ValueError("key needs at least one key")
        names = key_names(keys)
        same = (when, unless)
        for k in names:
            if any(k in rule.keys and rule.given == same for rule in self._keys):
                raise ValueError(f"key {k!r} already has a shortcut")
        check = condition(when, unless)

        def deco(fn: Handler) -> Handler:
            self._keys.append(KeyRule(names, fn, help, check, arity(fn) >= _MIN_ARGS_WITH_MSG, same, keep))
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

    def fallback(self, fn: Handler) -> Handler:
        """Handler for any message nothing else handled."""
        self._fallback = Rule(object, (), None, fn, arity(fn) >= _MIN_ARGS_WITH_MSG)
        return fn

    def mount(self, path: Any, sub: Any = None, *, when: Condition = None, unless: Condition = None) -> None:
        """Run the sub-model at `path` with its own Update: messages, shortcuts (also in `Footer()`), timers.

            update.mount("settings", settings_update)       # a field name or a dotted path ("page.form")
            update.mount(Shell.path, Shell.page_update)     # or functions/properties of the model
            update.mount(other)                             # another Update on the same model

        The sub-update's result is written back at `path`; callbacks in its cmd (`confirm(on_yes=...)`,
        `work(on_done=...)`) and `focus(...)` paths work on the sub-model. What it does not handle moves on.
        """
        if sub is None:
            path, sub = (), path
        self._mounts.append(Mount(_path_of(path), _update_of(sub), condition(when, unless)))

    # ------------------------------------------------------------ use

    def _active(self, model: Any) -> list[tuple[Mount, tuple, Update, Any]]:
        """The mounts that apply to `model` now: (mount, path, Update, sub-model)."""
        out = []
        for mount in self._mounts:
            found = mount.active(model)
            if found is not None:
                out.append((mount, *found))
        return out

    def dispatch(self, model: Any, msg: Any) -> Any:
        """Like `__call__`, but returns `UNHANDLED` if no handler handled it.

        A handler that returns None passes the message to the next one that matches.
        """
        rules: Iterable[Rule | KeyRule] = chain(self._keys, self._rules) if isinstance(msg, Key) else self._rules
        for rule in rules:  # for a key, its own rules come first
            if rule.accepts(model, msg):
                result = rule(model, msg)
                if result is not None:
                    return result
        for mount, path, update, sub in self._active(model):
            result = update.dispatch(sub, msg)
            if result is not UNHANDLED:
                return mount.scoped(model, path, result)
        result = self._fallback(model, msg) if self._fallback is not None else None
        return result if result is not None else UNHANDLED

    def __call__(self, model: Any, msg: Any) -> Any:
        result = self.dispatch(model, msg)
        return model if result is UNHANDLED else result

    def has_shortcut(self, model: Any, key: Key) -> bool:
        """True when a shortcut (`key(...)`, here or in a mounted Update) is active for `key` now."""
        return any(rule.accepts(model, key) for rule in self._keys) or any(
            update.has_shortcut(sub, key) for _, _, update, sub in self._active(model))

    def keeps(self, model: Any, key: Key) -> bool:
        """True when a shortcut given `keep=True` (here or in a mounted Update) is active for `key` now: the App
        runs it before the focused widget sees the key."""
        return any(rule.keep and rule.accepts(model, key) for rule in self._keys) or any(
            update.keeps(sub, key) for _, _, update, sub in self._active(model))

    def timers(self, model: Any) -> list[Timer]:
        """The timers active for `model` (the App runs them); a mounted one works on its sub-model."""
        out = [t for t in self._timers if t.when is None or t.when(model)]
        for _, path, update, sub in self._active(model):
            out += [t if not path else Timer(t.seconds, Scoped(t.fn, path), t.when and _Within(t.when, path))
                    for t in update.timers(sub)]
        return out

    def bindings(self, model: Any = None) -> list[tuple[str, str]]:
        """(key, help) pairs of the shortcuts active for `model` (all of them, if model is None): the mounted
        Updates' first, then these. Keys that share a help text show as one ("+/- zoom")."""
        if model is None:  # a mount's Update may depend on the model: only the fixed ones
            pairs = [p for m in self._mounts if isinstance(m.update, Update) for p in m.update.bindings()]
        else:
            pairs = [p for _, _, update, sub in self._active(model) for p in update.bindings(sub)]
        pairs += [(rule.label, rule.help) for rule in self._keys
                  if rule.help and (model is None or rule.when is None or rule.when(model))]
        return _merged(pairs)


def _merged(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """One entry per help text, its keys joined in order: [("+", "zoom"), ("-", "zoom")] -> [("+/-", "zoom")]."""
    keys: dict[str, list[str]] = {}
    for key, text in pairs:
        if key not in keys.setdefault(text, []):
            keys[text].append(key)
    return [("/".join(found), text) for text, found in keys.items()]
