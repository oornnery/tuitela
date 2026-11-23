"""Protocolos que os estados de widget seguem.

`Handles`: um estado que trata teclas sozinho (`Field`, `Selection`, `Suggest`, `TagsState`).
Com ele, o `Update.bind("campo")` liga as teclas ao estado sem handler escrito à mão.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Handles(Protocol):
    """Estado que sabe se uma tecla (ou colagem) é dele e devolve uma cópia nova ao tratá-la."""

    def handles(self, key: Any) -> bool: ...

    def handle(self, key: Any) -> Any: ...
