"""Protocols that widget states follow.

`Handles`: a state that handles keys on its own (`Field`, `Selection`, `Suggest`, `TagsState`).
With it, `Update.bind("field")` wires the keys to the state without a hand-written handler.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Handles(Protocol):
    """State that knows whether a key (or paste) is its own and returns a new copy when handling it."""

    def handles(self, key: Any) -> bool: ...

    def handle(self, key: Any) -> Any: ...
