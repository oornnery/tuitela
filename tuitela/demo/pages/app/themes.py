"""Themes: the palettes that ship with the library and the picker with preview."""

from __future__ import annotations

from .... import THEMES, Button, Row, Text, Update, color_mode, current_theme, pick_theme
from ....render.style import TOKENS
from ...page import Page

NAME_WIDTH = 18


def view(_state):
    active = current_theme().name
    with Row():
        yield Text("", width=NAME_WIDTH)
        yield Text("   ".join(t[:3] for t in TOKENS), style="$muted", wrap=False)
    for name, theme in THEMES.items():
        with Row():
            yield Text(name, style="bold" if name == active else "$muted", wrap=False, width=NAME_WIDTH)
            for token in TOKENS:
                yield Text("   ", style=f"on {getattr(theme, token)}", wrap=False)
    yield Text("")
    with Row():
        yield Button("Pick a theme (enter)", variant="primary", on_click=pick)
        yield Text("  ctrl+t opens the picker on any page", style="$muted")
    yield Text(f"terminal color mode: {color_mode()} (set_color_mode changes it)", style="$muted")


update = Update()


@update.key("enter", " ", help="open the picker")
def pick(state):
    return state, pick_theme()


PAGE = Page("Themes", "App", "the library themes and the picker with preview", view, '''
App(model, update, view, theme="nord", theme_key="ctrl+t")
return m, pick_theme(on_pick=chosen)    # previews while moving; chosen(m, name)
Theme("mine", bg="#101010", primary="#ff8800", ...)
color_mode()        # "truecolor", "256", "16" or "none"; set_color_mode("256")
''', update=update)
