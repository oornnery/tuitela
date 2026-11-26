"""Names that load their module on first use: the `__getattr__` of `tuitela`, `tuitela.fx` and `tuitela.widget`."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Callable
from typing import Any


def loader(namespace: str, sources: dict[str, str]) -> Callable[[str], Any]:
    """A module `__getattr__` for `namespace`: `sources` maps each name to the module under `tuitela` that defines
    it (a name that maps to itself is that module). The first use imports it and keeps it in the namespace."""

    def load(name: str) -> Any:
        module = sources.get(name)
        if module is None:
            raise AttributeError(f"module {namespace!r} has no attribute {name!r}")
        found = importlib.import_module(f"tuitela.{module}")
        value = found if module == name else getattr(found, name)
        setattr(sys.modules[namespace], name, value)  # next time it is a plain attribute
        return value

    return load
