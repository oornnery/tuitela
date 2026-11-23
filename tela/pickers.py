"""Seletor de tema em modal, com prévia ao passar pelos itens.

    ThemePicker(m.theme_sel)                       # dentro de layers(...)
    # no update: ↑/↓ ou MouseMove(target=("themes", i)) -> send(SetTheme(nome)) como prévia;
    # enter confirma; esc volta para o tema que estava antes.
"""

from __future__ import annotations

from .layout import Modal, Row
from .node import Text
from .style import TOKENS
from .theme import THEMES
from .widgets import Help


def theme_names() -> list[str]:
    return list(THEMES)


class ThemePicker(Modal):
    """Modal com os temas e a paleta de cada um. Cada linha é alvo de clique/hover: (id, índice)."""

    __slots__ = ()

    def __init__(self, selected: int, *, active: str | None = None, title: str = "Tema",
                 id: str = "themes") -> None:
        rows = []
        for i, (name, theme) in enumerate(THEMES.items()):
            on = i == selected
            chips = [Text("  ", style=f"on {getattr(theme, t)}", wrap=False) for t in TOKENS]
            label = Text(("› " if on else "  ", "$primary"), (name, "bold $primary" if on else "$fg"),
                         (" (atual)" if name == active else "", "$muted"), wrap=False, width=26)
            rows.append(Row(label, *chips, id=(id, i)))
        keys = Help([("↑/↓", "prévia"), ("enter", "aplica"), ("esc", "cancela")], wrap=False)
        super().__init__(*rows, Text(""), keys, title=title, width=56, id=id)
