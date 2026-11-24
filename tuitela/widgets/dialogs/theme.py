"""Theme picker in a modal, with a preview while moving through the items.

    ThemePicker(m.theme_sel)                       # inside layers(...)
    # in update: ↑/↓ or MouseMove(target=("themes", i)) -> send(SetTheme(name)) as a preview;
    # enter confirms; esc goes back to the previous theme.

With more than `VISIBLE` themes, the list scrolls by pages: the selected item's page is shown.
"""

from __future__ import annotations

from ...layout.overlay import Modal
from ...layout.stack import Row
from ...render.node import Text
from ...render.style import TOKENS
from ...render.theme import THEMES
from ..frame.footer import Help

VISIBLE = 10  # theme rows shown at once


def theme_names() -> list[str]:
    return list(THEMES)


class ThemePicker(Modal):
    """Modal with the themes and each one's palette. Each row is a click/hover target: (id, index)."""

    __slots__ = ()

    def __init__(self, selected: int, *, active: str | None = None, title: str = "Theme",
                 id: str = "themes") -> None:
        themes = list(THEMES.items())
        # whole page (not a window following the item): hovering does not make the list move
        start = selected // VISIBLE * VISIBLE
        rows = []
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
        keys = Help([("↑/↓", "preview"), ("enter", "apply"), ("esc", "cancel")], wrap=False)
        super().__init__(*rows, Text(""), keys, title=title, width=56, id=id)
