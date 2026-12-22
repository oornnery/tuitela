"""Theme picker: a modal with the themes and their colors, previewed while moving through them.

    return m, pick_theme(on_pick=chosen)           # chosen(m, name); esc goes back to the theme it had

With more than `VISIBLE` themes, the list scrolls by pages: the selected item's page is shown.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...core.effects import Pop, Push, Send, answer, dialog
from ...core.keys import Click, MouseMove
from ...core.state import Model, clamp
from ...core.update import Update
from ...layout.overlay import BACKDROP, Modal
from ...render.look import SetLook
from ...render.node import Node, Row, Text
from ...render.style import TOKENS
from ...render.theme import THEMES, current_theme
from ..frame.footer import Help
from .keys import Keys, KeyTable

VISIBLE = 10  # theme rows shown at once
THEME_TAG = "themes"  # the click and hover targets of the rows: (THEME_TAG, index)


def theme_names() -> list[str]:
    return list(THEMES)


class ThemePicker(Modal):
    """Modal with the themes and each one's palette. Each row is a click/hover target: (id, index)."""

    __slots__ = ()

    def __init__(self, selected: int, *, active: str | None = None, title: str = "Theme",
                 id: str = THEME_TAG, keys: Node | None = None) -> None:
        themes = list(THEMES.items())
        # whole page (not a window following the item): hovering does not make the list move
        start = selected // VISIBLE * VISIBLE
        rows: list[Node] = []
        for i in range(start, start + min(VISIBLE, len(themes))):
            if i >= len(themes):
                rows.append(Text(""))  # pads the last page: the window keeps its height
                continue
            name, theme = themes[i]
            on = i == selected
            chips = [Text("  ", style=f"on {getattr(theme, t)}", wrap=False) for t in TOKENS]
            label = Text(("› " if on else "  ", "$primary"), (name, "bold $primary" if on else "$fg"),
                         (" (current)" if name == active else "", "$muted"), wrap=False, width=26)
            rows.append(Row(label, *chips, id=(id, i)))
        help_line = Help([("↑/↓", "preview"), ("enter", "apply"), ("esc", "cancel")], wrap=False)
        super().__init__(*rows, keys or Text(""), help_line, title=title, width=56, id=id)


THEME_KEYS = KeyTable((("up", "step", -1), ("k", "step", -1), ("down", "step", 1), ("j", "step", 1),
                       ("enter", "pick"), (" ", "pick"), ("esc", "back"), ("q", "back")))


class Themes(Model):
    """The theme picker's model: the theme it opened with (esc goes back to it) and the marked one."""

    before: str = ""
    index: int = 0
    keys: KeyTable = THEME_KEYS


def _preview(t: Themes, index: int) -> Any:
    names = theme_names()
    index = clamp(index, 0, len(names) - 1)
    return t if index == t.index else (t.set(index=index), Send(SetLook(theme=names[index])))


def _step(t: Themes, delta: int) -> Any:
    return _preview(t, t.index + delta)


def _hovered(t: Themes, msg: MouseMove) -> Any:
    return _preview(t, msg.target[1])


def _picked(t: Themes) -> tuple[Themes, Pop]:
    return t, answer("pick", theme_names()[t.index])


def _clicked(t: Themes, msg: Click) -> tuple[Themes, list]:
    moved = _preview(t, msg.target[1])
    model, preview = moved if isinstance(moved, tuple) else (moved, None)
    return model, [preview, answer("pick", theme_names()[model.index])]


def _back(t: Themes) -> tuple[Themes, list]:
    return t, [Send(SetLook(theme=t.before)), Pop()]


_UPDATE = Update()
_UPDATE.on(MouseMove, target=(THEME_TAG, int))(_hovered)
_UPDATE.on(Click, target=(THEME_TAG, int))(_clicked)
_UPDATE.on(Click, target=BACKDROP)(_back)


def _view(t: Themes) -> ThemePicker:
    return ThemePicker(t.index, active=t.before, keys=Keys(t.keys, on={"step": _step, "pick": _picked, "back": _back}))


def pick_theme(*, on_pick: Callable | None = None, on_cancel: Callable | None = None) -> Push:
    """Theme list that previews while browsing: calls `on_pick(model, name)` or `on_cancel(model)`."""
    name = current_theme().name
    return dialog(Themes(name, theme_names().index(name)), _view, _UPDATE, on_pick=on_pick, on_cancel=on_cancel)
