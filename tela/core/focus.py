"""`Focus`: which part of the screen receives the keys. Immutable model, like the rest of the state.

    class Screen(Model):
        focus: Focus = Focus(("list", "search"))

    update.focus("focus")          # tab/shift+tab and a click on the id change the focus
    m.focus.is_on("search")        # in the view
"""

from __future__ import annotations

from .state import Model


class Focus(Model):
    """Focusable names, in order, and the one focused now (the first, if `current` is left empty)."""

    names: tuple[str, ...]
    current: str = ""

    def __post_init__(self) -> None:
        names = tuple(self.names)
        if not names:
            raise ValueError("Focus needs at least one name")
        if len(set(names)) != len(names):
            raise ValueError(f"Focus with a repeated name: {', '.join(names)}")
        current = self.current or names[0]
        if current not in names:
            raise ValueError(f"unknown focus: {current!r} (options: {', '.join(names)})")
        object.__setattr__(self, "names", names)  # normalize on construction, before anyone sees the object
        object.__setattr__(self, "current", current)

    @property
    def index(self) -> int:
        return self.names.index(self.current)

    def is_on(self, name: str) -> bool:
        return self.current == name

    def to(self, name: str) -> Focus:
        if name not in self.names:
            raise ValueError(f"unknown focus: {name!r} (options: {', '.join(self.names)})")
        return self.set(current=name)

    def next(self) -> Focus:
        return self.set(current=self.names[(self.index + 1) % len(self.names)])

    def prev(self) -> Focus:
        return self.set(current=self.names[(self.index - 1) % len(self.names)])
