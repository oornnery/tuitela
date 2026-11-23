"""Diálogo de ajustes: uma lista de chaves liga/desliga e de escolhas, aplicadas na hora.

    return m, settings([
        Setting("markdown", "Markdown", m.markdown, help="formata as respostas"),
        Setting("modo", "Modo", m.modo, options=("leitura", "auto", "total")),
    ], tag="ajustes")

    @update.on(Changed, tag="ajustes")          # chega a cada mudança, com o diálogo ainda aberto
    def mudou(m, msg):
        return m.set(**{msg.key: msg.value})
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ..core.effects import Changed, Closed, OpenDialog
from ..core.keys import Click, Key
from ..layout.overlay import Modal
from ..layout.stack import row, spacer
from ..render.node import Node, Text
from .forms import Switch
from .lists import Help

SETTINGS_WIDTH = 64
MARKER = "› "
PREVIOUS_KEYS = ("up", "k", "shift+tab")
NEXT_KEYS = ("down", "j", "tab")


@dataclass(frozen=True)
class Setting:
    """Um ajuste: liga/desliga (`value` é bool) ou uma escolha entre `options` (`value` é uma delas)."""

    key: str
    label: str
    value: Any
    options: tuple = ()
    help: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "options", tuple(self.options))
        if self.options and self.value not in self.options:
            raise ValueError(f"Setting {self.key!r}: {self.value!r} não está em {self.options}")
        if not self.options and not isinstance(self.value, bool):
            raise ValueError(f"Setting {self.key!r}: sem options, value precisa ser True ou False")

    def step(self, delta: int) -> Setting:
        """O próximo valor: escolhas giram; liga/desliga vai para ligado (+1) ou desligado (-1)."""
        if self.options:
            return replace(self, value=self.options[(self.options.index(self.value) + delta) % len(self.options)])
        return replace(self, value=delta > 0)

    def toggle(self) -> Setting:
        return self.step(1) if self.options else replace(self, value=not self.value)


@dataclass(frozen=True)
class SettingsDialog:
    items: tuple[Setting, ...]
    title: str
    tag: Hashable
    sel: int = 0

    def _change(self, index: int, new: Setting):
        if new == self.items[index]:
            return replace(self, sel=index), []
        items = self.items[:index] + (new,) + self.items[index + 1:]
        return replace(self, items=items, sel=index), [Changed(self.tag, new.key, new.value)]

    def handle(self, ev: Any):
        current = self.items[self.sel]
        match ev:
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Closed(self.tag)]
            case Key(name=name) if name in PREVIOUS_KEYS + NEXT_KEYS:
                step = -1 if name in PREVIOUS_KEYS else 1
                return replace(self, sel=(self.sel + step) % len(self.items)), []
            case Key(name="enter" | " "):
                return self._change(self.sel, current.toggle())
            case Key(name="left" | "h"):
                return self._change(self.sel, current.step(-1))
            case Key(name="right" | "l"):
                return self._change(self.sel, current.step(1))
            case Click(target=("setting", int(i))):
                return self._change(i, self.items[i].toggle())
        return self, []

    def _row(self, i: int, item: Setting) -> Node:
        on = i == self.sel
        label = Text((MARKER if on else " " * len(MARKER), "$primary"), (item.label, "bold $primary" if on else ""),
                     wrap=False)
        if item.options:
            control: Node = Text(("‹ ", "$muted"), (str(item.value), "bold" if on else ""), (" ›", "$muted"),
                                 wrap=False)
        else:
            control = Switch(item.value)
        return row(label, spacer(), control, id=("setting", i))

    def view(self) -> Node:
        hint = self.items[self.sel].help
        return Modal(
            *(self._row(i, item) for i, item in enumerate(self.items)),
            Text(""),
            Text(hint or " ", style="$muted"),
            Text(""),
            Help([("↑/↓", "move"), ("space", "toggle"), ("←/→", "change"), ("esc", "close")], wrap=False),
            title=self.title,
            width=SETTINGS_WIDTH,
            id="dialog",
        )


def settings(items: Sequence[Setting], *, title: str = "Settings", tag: Hashable = "settings") -> OpenDialog:
    """Diálogo com os ajustes. Cada mudança manda Changed(tag, key, value) na hora; fechar manda Closed(tag)."""
    if not items:
        raise ValueError("settings: passe pelo menos um Setting")
    return OpenDialog(SettingsDialog(tuple(items), title, tag))
