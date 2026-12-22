"""fx: what an update returns besides the model, in one namespace.

    from tuitela import fx

    return m, [fx.copy(text), fx.toast("copied", "success")]
    return m, fx.confirm("Delete?", danger=True, on_yes=delete)
    return m, fx.work(fetch, name="load", on_done=loaded)

Effects: `send`, `toast`, `copy`, `focus`, `focus_back`, `push`, `pop`, `run` (a program in the terminal),
`screenshot` (the frame on screen to a file),
`work` and `cancel` (a job in a thread), `look` (the theme, border, solid look and colors) and `quit`.
Dialogs: `alert`, `confirm`, `choose`, `prompt`, `find`, `menu`, `settings`, `pick_file`, `pick_date`,
`pick_color` and `pick_theme`. Each name loads its module on first use, like the names of `tuitela`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .loader import loader

if TYPE_CHECKING:  # re-exports: pyproject.toml lets F401 pass in this file
    from .core.effects import copy, focus, focus_back, look, pop, push, run, screenshot, send, toast
    from .core.routing import quit
    from .core.worker import cancel, work
    from .layout.menu import menu
    from .widgets.data.finder import find
    from .widgets.dialogs.ask import alert, choose, confirm, prompt
    from .widgets.dialogs.color import pick_color
    from .widgets.dialogs.date import pick_date
    from .widgets.dialogs.file import pick_file
    from .widgets.dialogs.settings import settings
    from .widgets.dialogs.theme import pick_theme

# name -> module that defines it, as in `tuitela/__init__.py`
_SOURCES = {
    "copy": "core.effects",
    "focus": "core.effects",
    "focus_back": "core.effects",
    "look": "core.effects",
    "pop": "core.effects",
    "screenshot": "core.effects",
    "push": "core.effects",
    "run": "core.effects",
    "send": "core.effects",
    "toast": "core.effects",
    "quit": "core.routing",
    "cancel": "core.worker",
    "work": "core.worker",
    "menu": "layout.menu",
    "find": "widgets.data.finder",
    "alert": "widgets.dialogs.ask",
    "choose": "widgets.dialogs.ask",
    "confirm": "widgets.dialogs.ask",
    "prompt": "widgets.dialogs.ask",
    "pick_color": "widgets.dialogs.color",
    "pick_date": "widgets.dialogs.date",
    "pick_file": "widgets.dialogs.file",
    "settings": "widgets.dialogs.settings",
    "pick_theme": "widgets.dialogs.theme",
}


__getattr__ = loader(__name__, _SOURCES)


def __dir__() -> list[str]:
    return sorted(_SOURCES)
