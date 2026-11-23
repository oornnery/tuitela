"""Key names: labels for the help and aliases accepted by `Update.key`."""

from __future__ import annotations

KEY_LABELS = {
    " ": "space", "up": "↑", "down": "↓", "left": "←", "right": "→", "enter": "enter",
    "esc": "esc", "tab": "tab", "shift+tab": "⇧tab", "backspace": "⌫", "pgup": "pgup", "pgdn": "pgdn",
}
_ALIASES = {"space": " ", "escape": "esc", "return": "enter"}


def key_names(keys: tuple[str, ...]) -> tuple[str, ...]:
    """Replace aliases ("space", "escape", "return") with the name that arrives in `Key`."""
    return tuple(_ALIASES.get(k, k) for k in keys)


def key_label(keys: tuple[str, ...]) -> str:
    """Label for the help: ("up", "k") -> "↑/k"."""
    return "/".join(KEY_LABELS.get(k, k) for k in keys)
