"""The keys of a dialog, as a widget: `KeyTable` says what each key means and `Keys` (it draws nothing) reports it.

    Keys(m.keys, on={"step": step, "pick": picked})      # m.keys: KeyTable((("up", "step", -1), ("enter", "pick")))
"""

from __future__ import annotations

from typing import Any

from ...core.state import Model
from ...render.buffer import Buffer
from ...render.node import Rect, Widget

KEYS = "keys"  # the focus key of the widget


class KeyTable(Model):
    """`(key, event, value)` rows: a key reports its event, with the value of its row, to the `on_<event>` of `Keys`."""

    table: tuple[tuple[Any, ...], ...] = ()

    def handles(self, msg: Any) -> bool:
        return any(row[0] == getattr(msg, "name", None) for row in self.table)

    def handle(self, msg: Any) -> tuple[KeyTable, tuple[tuple[str, Any], ...]]:
        events = tuple((row[1], row[2] if len(row) > 2 else None) for row in self.table if row[0] == msg.name)
        return self, events[:1]


class Keys(Widget):
    """A widget of one blank cell that holds the focus of a dialog and takes the keys of its `KeyTable`."""

    __slots__ = ()

    def __init__(self, state: KeyTable, *, on: dict[str, Any]) -> None:
        super().__init__(state=state, key=KEYS, on=on)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 1, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        return None
