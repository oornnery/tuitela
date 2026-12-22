"""The App's help panel and command palette: `Commands`, the part of `App` that routes (it extends `Router`).

`AppKeys.help` ("?") shows and hides a panel with every active shortcut, the focused widget's keys and the App's
own keys, grouped; `AppKeys.palette` (ctrl+p) opens the same keys in a fuzzy finder, and picking one runs it as if
it was pressed. Each is the App's only when the app's `Update` does not handle the key (a shortcut, a handler, a
mounted Update) and no focused widget takes it: an app that binds "?" or ctrl+p keeps it.
"""

from __future__ import annotations

from typing import Any

from ..layout.box import Panel
from ..layout.stack import Align
from ..render.node import Col, Node, Text
from ..widgets.data.finder import find
from ..widgets.dialogs.theme import pick_theme
from ..widgets.frame.footer import Help
from .keymap import key_from_label, key_label
from .keys import Key
from .routing import Router
from .update import UNHANDLED, Update

PANEL_TITLE = "Keys"
PALETTE_TITLE = "Commands"
APP_GROUP = "App"  # the group of the App's own keys
SHORTCUTS_GROUP = "Shortcuts"  # the group of the app's shortcuts
PANEL_MARGIN = (0, 1, 1, 0)  # top, right, bottom, left: the footer's row stays in sight
CLOSE_KEY = "esc"  # closes the help panel
GROUP_GAP = 1  # rows between the groups of the panel

Group = tuple[str, list[tuple[str, str]]]


class Commands(Router):
    """Mixin of `App`: the help panel (`keys.help`) and the command palette (`keys.palette`)."""

    def _init_commands(self) -> None:
        self._help = False  # the help panel is shown

    # ------------------------------------------------------------ keys

    def _update(self, model: Any, msg: Any) -> Any:
        """The help and palette keys reach the app's update first; the App takes them when it leaves them. With
        the panel open, esc closes it before the app's own esc: the panel is what the user sees on top."""
        if self._help and not self._modal and isinstance(msg, Key) and msg.name == CLOSE_KEY:
            self._help = False
            return model
        if self._modal or not isinstance(msg, Key) or msg.name not in self.keys.commands():
            return super()._update(model, msg)
        if not isinstance(self.update, Update):  # a plain function: no way to know what it takes, so it keeps all
            return super()._update(model, msg)
        result = self.update.dispatch(model, msg)
        return self._command(model, msg.name) if result is UNHANDLED else result

    def _command(self, model: Any, name: str) -> Any:
        """Run the key `name` for the app: the App's own keys, else the app's update as if it was pressed."""
        if name == self.keys.help:
            self._help = not self._help
            return model
        if name == self.keys.palette:
            return model, find(self._palette_items(model), title=PALETTE_TITLE, on_pick=self._picked)
        if name == self.keys.theme:
            return model, pick_theme()
        return super()._update(model, Key(name))

    def _picked(self, model: Any, label: str) -> Any:
        """A command picked in the palette: its key, as if it was pressed."""
        return self._command(model, key_from_label(label))

    # ------------------------------------------------------------ what the panel and the palette list

    def _shortcuts(self, model: Any) -> list[tuple[str, str]]:
        bindings = getattr(self.update, "bindings", None)
        return list(bindings(model)) if callable(bindings) else []

    def _app_pairs(self, model: Any, node: Any) -> list[tuple[str, str]]:
        """The App's own keys that work now: the app's shortcuts and the focused widget have not taken them."""
        keys = self.keys
        quit_key = key_label(keys.quit) if keys.quit else None
        named = ((keys.palette, "commands"), (keys.help, "help"), (keys.theme, "theme"),
                 (keys.screenshot, "screenshot"), (keys.record, "record"), (quit_key, "quit"))
        pairs = []
        for label, what in named:
            if not label:
                continue
            key = Key(key_from_label(label))
            if not self._shortcut(model, key) and not (node is not None and node.handles(key)):
                pairs.append((label, what))
        return pairs

    def _palette_items(self, model: Any) -> list[tuple[str, str, str]]:
        """(command, key label, key label): the app's shortcuts, then the App's own keys but the palette's."""
        pairs = self._shortcuts(model) + [p for p in self._app_pairs(model, None) if p[1] != "commands"]
        return [(what, label, label) for label, what in pairs]

    def _key_groups(self) -> list[Group]:
        """The panel's groups: the app's shortcuts, the focused widget's keys (under its name), the App's keys."""
        entry = self._focused()
        node = self._fresh(entry) if entry is not None else None
        groups: list[Group] = [(SHORTCUTS_GROUP, self._shortcuts(self.model))]
        if node is not None:
            groups.append((type(node).__name__, list(node.hints)))
        groups.append((APP_GROUP, self._app_pairs(self.model, node)))
        return [(title, pairs) for title, pairs in groups if pairs]

    def _keys_layer(self) -> Node | None:
        """The help panel, in the bottom right corner above the footer; None when it is hidden or a dialog is
        open. shortcut: one column, clipped on a short screen; split the groups into columns if it matters."""
        if not self._help or self._modal:
            return None
        blocks = [Col(Text(title, style="bold"), Help(pairs, rows=True)) for title, pairs in self._key_groups()]
        return Align(Panel(Col(*blocks, gap=GROUP_GAP), title=PANEL_TITLE), "right", "bottom", margin=PANEL_MARGIN)
