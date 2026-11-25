"""Key names: labels for the help and aliases accepted by `Update.key`."""

from __future__ import annotations

KEY_LABELS = {
    " ": "space", "up": "↑", "down": "↓", "left": "←", "right": "→", "enter": "enter",
    "esc": "esc", "tab": "tab", "shift+tab": "⇧tab", "backspace": "⌫", "pgup": "pgup", "pgdn": "pgdn",
}
_ALIASES = {"space": " ", "escape": "esc", "return": "enter"}


_NAMES = {label: name for name, label in KEY_LABELS.items()}


def key_from_label(label: str) -> str:
    """The key a shortcut label stands for: "↑/k" -> "up", "space" -> " ", "ctrl+p" -> "ctrl+p"."""
    first = label if label == "/" else label.split("/", maxsplit=1)[0]
    return _NAMES.get(first, first)


ARROWS = "←↑↓→"


def keys_in_label(label: str) -> list[tuple[str, str]]:
    """The keys a shortcut label shows, as (shown text, key name): "↑/k" -> [("↑", "up"), ("k", "k")],
    "←↑↓→" -> one per arrow. Used to make each key of a hint its own button."""
    if label == "/":
        return [("/", "/")]
    out: list[tuple[str, str]] = []
    for part in label.split("/"):
        pieces = list(part) if len(part) > 1 and all(ch in ARROWS for ch in part) else [part]
        out += [(piece, _NAMES.get(piece, piece)) for piece in pieces if piece]
    return out


def key_names(keys: tuple[str, ...]) -> tuple[str, ...]:
    """Replace aliases ("space", "escape", "return") with the name that arrives in `Key`."""
    return tuple(_ALIASES.get(k, k) for k in keys)


def key_label(keys: tuple[str, ...]) -> str:
    """Label for the help: ("up", "k") -> "↑/k"."""
    return "/".join(KEY_LABELS.get(k, k) for k in keys)
