"""Automatic wiring between the model and the widgets: where each state lives, write-back and callbacks.

A widget receives its state object (`Input(m.draft)`); the App finds the path of that object in the model by
identity (`index`), and after a key or click writes the new state back at that path (`set_path`).
Callbacks (`on_submit=save`, `on_yes=remove`) are called by arity: `fn(model)` or `fn(model, value)`.
"""

from __future__ import annotations

import inspect
import weakref
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import fields, is_dataclass, replace
from functools import lru_cache, partial
from itertools import chain
from typing import Any

from ..render.node import UNSET
from .state import Model

Path = tuple  # field names (str) and tuple positions (int), from the model down to the state
_MIN_ARGS_WITH_VALUE = 2
ARITY_CACHE = 512  # callables whose arity is kept
_PLAIN = frozenset((str, int, float, bool, bytes, type(None)))  # values that never hold a widget state
_ROWS = frozenset((tuple,))
# id(model) -> (weak ref to it, the model `set_path` put in its place): a callback bound to a sub-model follows
# the App's own edits to it (`find`). An entry lives as long as the replaced model does.
_successors: dict[int, tuple[weakref.ref, Any]] = {}
_dying: list[Any] = []  # entries of `_successors` on their way out


def is_state(obj: Any) -> bool:
    """A widget state: an object that handles messages (Field, ListState, SelectState...)."""
    return callable(getattr(type(obj), "handle", None))


@lru_cache(maxsize=512)
def _field_names(cls: Any) -> tuple[str, ...]:
    return tuple(f.name for f in fields(cls))


Found = tuple[tuple[int, Path], ...]  # (id(state), path inside a model or tuple) of the states it holds
Memo = dict[int, tuple[Any, Found]]  # id(part) -> (part, what it holds)
# The parts of the last model indexed and what each holds: a model change rebuilds the path to what changed and
# reuses every part kept as it was (a long tuple of messages is not walked again for each key or token).
_memo: Memo = {}


def _found(obj: Any, path: Path, memo: Memo, seen: Memo) -> Found:
    """The states inside `obj` (a Model or a tuple, at `path`), from `memo` when `obj` was walked before."""
    hit = memo.get(id(obj))
    if hit is not None and hit[0] is obj:
        seen[id(obj)] = hit
        return hit[1]
    out: list[tuple[int, Path]] = []
    in_model = isinstance(obj, Model)
    for name, value in _parts(obj):
        if in_model and not isinstance(value, (Model, tuple)):  # a model's states are models
            if isinstance(value, (dict, list)):
                _refuse(value, (*path, name))
        elif is_state(value):
            out.append((id(value), (name,)))
        elif isinstance(value, (Model, tuple)):
            inside = _found(value, (*path, name), memo, seen)
            if inside:
                out.extend((key, (name, *where)) for key, where in inside)
    found = tuple(out)
    seen[id(obj)] = (obj, found)
    return found


def _parts(obj: Any) -> Iterator[tuple[Any, Any]]:
    """(field name or position, value) of a Model or of a tuple that can hold states."""
    if isinstance(obj, tuple):
        if obj and not _plain(obj):
            yield from enumerate(obj)
    elif isinstance(obj, Model) and is_dataclass(obj):
        for name in _field_names(type(obj)):
            yield name, getattr(obj, name)


def _plain(items: tuple) -> bool:
    """True when the tuple holds only plain values (lines of text) or only tuples of them (the rows of a table):
    nothing to walk. The checks run in C: about 2 ms for 100 thousand items, once per frame the model changed."""
    if _PLAIN.issuperset(map(type, items)):
        return True
    return type(items[0]) is tuple and _ROWS.issuperset(map(type, items)) and \
        _PLAIN.issuperset(map(type, chain.from_iterable(items)))


def _refuse(holder: dict | list, path: Path) -> None:
    """A dict or list in the model must not hold widget states: the App could not write their edits back."""
    items = tuple(holder.values() if isinstance(holder, dict) else holder)
    if _found(items, path, {}, {}):
        kind = type(holder).__name__
        raise TypeError(f"{_dotted(path)} is a {kind} that holds widget states: use a tuple (or a Model), "
                        f"so the App can write their edits back")


def index(model: Any) -> dict[int, Path]:
    """id(state) -> path of every widget state in the model: fields, nested models and tuples (at any position).
    The same state object at two paths is an error (the App could not tell where to write it back), and so is a
    state inside a dict or a list."""
    global _memo
    out: dict[int, Path] = {}
    if not isinstance(model, Model) or is_state(model):
        return out
    seen: Memo = {}
    for key, path in _found(model, (), _memo, seen):
        found = out.get(key)
        if found is not None:
            kind = type(get_path(model, path)).__name__
            raise ValueError(f"the same {kind} is in two fields ({_dotted(found)} and {_dotted(path)}); "
                             f"give each its own {kind}()")
        out[key] = path
    _memo = seen
    return out


def _places(obj: Any, path: Path) -> Iterator[tuple[Any, Path]]:
    """Every model and tuple inside `obj`, with its path."""
    yield obj, path
    if isinstance(obj, tuple):
        if not _plain(obj):
            for i, item in enumerate(obj):
                yield from _places(item, (*path, i))
    elif isinstance(obj, Model) and is_dataclass(obj):
        for name in _field_names(type(obj)):
            value = getattr(obj, name)
            if isinstance(value, (Model, tuple)):
                yield from _places(value, (*path, name))


def _forget(successors: dict[int, Any], dying: list[Any], key: int, _gone: Any) -> None:
    """The model `key` died. The table and the list come as arguments: at interpreter exit this module's globals are
    already None when the last models die. Its successor may die with the entry, and the next one with it, so the
    entries wait in `dying` and go one at a time: thousands of edits in a row would not fit in the call stack."""
    entry = successors.pop(key, None)
    dying.append(entry)
    first = dying[0] is entry
    del entry  # this frame must not be the one that keeps it
    if first:
        while dying:
            dying[0] = None  # may add the next one
            del dying[0]


def _succeed(old: Any, new: Any) -> None:
    if old is new or not isinstance(old, Model):
        return
    key = id(old)
    with suppress(TypeError):  # a model that cannot be weakly referenced (__slots__) has no lineage
        _successors[key] = (weakref.ref(old, partial(_forget, _successors, _dying, key)), new)


def _lineage(obj: Any) -> set[int]:
    """id of `obj` and of each model `set_path` put in its place since, in turn."""
    ids: set[int] = set()
    while id(obj) not in ids:
        ids.add(id(obj))
        entry = _successors.get(id(obj))
        if entry is None or entry[0]() is not obj:
            break
        obj = entry[1]
    return ids


def find(model: Any, path: Path, anchor: Any) -> Path | None:
    """Where `anchor` (a sub-model, or what the App's edits made of it) is in `model` now: at `path` when it did not
    move, else found by identity. None when it left the model."""
    ids = _lineage(anchor)
    with suppress(AttributeError, IndexError, KeyError, TypeError):  # the model changed shape
        if id(get_path(model, path)) in ids:
            return path
    return next((where for obj, where in _places(model, ()) if id(obj) in ids), None)


def _dotted(path: Path) -> str:
    return ".".join(str(p) for p in path)


def get_path(model: Any, path: Path) -> Any:
    for part in path:
        model = model[part] if isinstance(part, int) else getattr(model, part)
    return model


def set_path(model: Any, path: Path, value: Any) -> Any:
    """The model with `value` at `path`, rebuilt along the way (`replace` on dataclasses, new tuples)."""
    if not path:
        _succeed(model, value)
        return value
    head, rest = path[0], path[1:]
    if isinstance(head, int):
        return model[:head] + (set_path(model[head], rest, value),) + model[head + 1 :]
    new = replace(model, **{head: set_path(getattr(model, head), rest, value)})
    _succeed(model, new)
    return new


def arity(fn: Callable) -> int:
    """Positional parameters of `fn` (1 when it cannot be told). Kept per callable: `inspect.signature` is slow and
    a callback runs on every key or every chunk of output."""
    try:
        return _kept_arity(fn)
    except TypeError:  # a callable object that cannot be hashed
        return _arity(fn)


def _arity(fn: Callable) -> int:
    try:
        return len([p for p in inspect.signature(fn).parameters.values()
                    if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return 1


_kept_arity = lru_cache(maxsize=ARITY_CACHE)(_arity)


def call(fn: Callable, model: Any, value: Any = UNSET) -> Any:
    """Call a callback by its arity: `fn(model)` or `fn(model, value)`."""
    if value is UNSET or arity(fn) < _MIN_ARGS_WITH_VALUE:
        return fn(model)
    return fn(model, value)
