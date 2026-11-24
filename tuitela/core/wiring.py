"""Automatic wiring between the model and the widgets: where each state lives, write-back and callbacks.

A widget receives its state object (`Input(m.draft)`); the App finds the path of that object in the model by
identity (`index`), and after a key or click writes the new state back at that path (`set_path`).
Callbacks (`on_submit=save`, `on_yes=remove`) are called by arity: `fn(model)` or `fn(model, value)`.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import fields, is_dataclass, replace
from functools import lru_cache
from typing import Any

from ..render.node import UNSET
from .state import Model

Path = tuple  # field names (str) and tuple positions (int), from the model down to the state
_MIN_ARGS_WITH_VALUE = 2


def is_state(obj: Any) -> bool:
    """A widget state: an object that handles messages (Field, ListState, SelectState...)."""
    return callable(getattr(type(obj), "handle", None))


@lru_cache(maxsize=512)
def _field_names(cls: Any) -> tuple[str, ...]:
    return tuple(f.name for f in fields(cls))


def _walk(obj: Any, path: Path, out: dict[int, Path]) -> None:
    if is_state(obj):
        found = out.get(id(obj))
        if found is not None:
            kind = type(obj).__name__
            raise ValueError(f"the same {kind} is in two fields ({_dotted(found)} and {_dotted(path)}); "
                             f"give each its own {kind}()")
        out[id(obj)] = path
        return
    if isinstance(obj, tuple):
        # only tuples of models or states: a tuple of plain values is never walked item by item
        if obj and (is_state(obj[0]) or isinstance(obj[0], Model)):
            for i, item in enumerate(obj):
                _walk(item, (*path, i), out)
        return
    if isinstance(obj, Model) and is_dataclass(obj):
        for name in _field_names(type(obj)):
            value = getattr(obj, name)
            if isinstance(value, (Model, tuple)):
                _walk(value, (*path, name), out)


def index(model: Any) -> dict[int, Path]:
    """id(state) -> path of every widget state in the model: fields, nested models and tuples of models/states.
    The same state object at two paths is an error (the App could not tell where to write it back)."""
    out: dict[int, Path] = {}
    if isinstance(model, Model) and not is_state(model):
        _walk(model, (), out)
    return out


def _dotted(path: Path) -> str:
    return ".".join(str(p) for p in path)


def get_path(model: Any, path: Path) -> Any:
    for part in path:
        model = model[part] if isinstance(part, int) else getattr(model, part)
    return model


def set_path(model: Any, path: Path, value: Any) -> Any:
    """The model with `value` at `path`, rebuilt along the way (`replace` on dataclasses, new tuples)."""
    if not path:
        return value
    head, rest = path[0], path[1:]
    if isinstance(head, int):
        return model[:head] + (set_path(model[head], rest, value),) + model[head + 1 :]
    return replace(model, **{head: set_path(getattr(model, head), rest, value)})


def arity(fn: Callable) -> int:
    try:
        return len([p for p in inspect.signature(fn).parameters.values()
                    if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return 1


def call(fn: Callable, model: Any, value: Any = UNSET) -> Any:
    """Call a callback by its arity: `fn(model)` or `fn(model, value)`."""
    if value is UNSET or arity(fn) < _MIN_ARGS_WITH_VALUE:
        return fn(model)
    return fn(model, value)
