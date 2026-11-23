"""Seletor de tema em modal, com prévia ao passar pelos itens.

    ThemePicker(m.theme_sel)                       # dentro de layers(...)
    # no update: ↑/↓ ou MouseMove(target=("themes", i)) -> send(SetTheme(nome)) como prévia;
    # enter confirma; esc volta para o tema que estava antes.

Com mais de `VISIBLE` temas, a lista rola em páginas: a do item selecionado aparece.
"""

from __future__ import annotations

from ..layout.overlay import Modal
from ..layout.stack import Row
from ..render.node import Text
from ..render.style import TOKENS
from ..render.theme import THEMES
from .lists import Help

VISIBLE = 10  # linhas de tema mostradas de uma vez


def theme_names() -> list[str]:
    return list(THEMES)


class ThemePicker(Modal):
    """Modal com os temas e a paleta de cada um. Cada linha é alvo de clique/hover: (id, índice)."""

    __slots__ = ()

    def __init__(self, selected: int, *, active: str | None = None, title: str = "Theme",
                 id: str = "themes") -> None:
        themes = list(THEMES.items())
        # página inteira (não uma janela que segue o item): passar o mouse não faz a lista andar
        start = selected // VISIBLE * VISIBLE
        rows = []
        for i in range(start, start + min(VISIBLE, len(themes))):
            if i >= len(themes):
                rows.append(Text(""))  # completa a última página: a janela não muda de altura
                continue
            name, theme = themes[i]
            on = i == selected
            chips = [Text("  ", style=f"on {getattr(theme, t)}", wrap=False) for t in TOKENS]
            label = Text(("› " if on else "  ", "$primary"), (name, "bold $primary" if on else "$fg"),
                         (" (current)" if name == active else "", "$muted"), wrap=False, width=26)
            rows.append(Row(label, *chips, id=(id, i)))
        keys = Help([("↑/↓", "preview"), ("enter", "apply"), ("esc", "cancel")], wrap=False)
        super().__init__(*rows, Text(""), keys, title=title, width=56, id=id)
