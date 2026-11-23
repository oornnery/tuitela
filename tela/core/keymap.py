"""Nomes de teclas: rótulos para a ajuda e apelidos aceitos em `Update.key`."""

from __future__ import annotations

KEY_LABELS = {
    " ": "espaço", "up": "↑", "down": "↓", "left": "←", "right": "→", "enter": "enter",
    "esc": "esc", "tab": "tab", "shift+tab": "⇧tab", "backspace": "⌫", "pgup": "pgup", "pgdn": "pgdn",
}
_ALIASES = {"space": " ", "escape": "esc", "return": "enter"}


def key_names(keys: tuple[str, ...]) -> tuple[str, ...]:
    """Troca apelidos ("space", "escape", "return") pelo nome que chega no `Key`."""
    return tuple(_ALIASES.get(k, k) for k in keys)


def key_label(keys: tuple[str, ...]) -> str:
    """Rótulo para a ajuda: ("up", "k") -> "↑/k"."""
    return "/".join(KEY_LABELS.get(k, k) for k in keys)
