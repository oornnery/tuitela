"""Temas: as paletas que vêm com a lib e o seletor com prévia."""

from __future__ import annotations

from ... import THEMES, Button, Click, Text, Update, col, color_mode, current_theme, pick_theme, row
from ...render.style import TOKENS
from ..page import Ctx, Page

NAME_WIDTH = 18


def view(_state, ctx: Ctx):
    active = current_theme().name
    rows = [row(Text(name, style="bold" if name == active else "$muted", wrap=False, width=NAME_WIDTH),
                *[Text("   ", style=f"on {getattr(theme, t)}", wrap=False) for t in TOKENS])
            for name, theme in THEMES.items()]
    legend = Text("   ".join(t[:3] for t in TOKENS), style="$muted", wrap=False)
    return col(row(Text("", width=NAME_WIDTH), legend), *rows, Text(""),
               row(Button("Escolher tema (enter)", variant="primary", id="pick-theme"),
                   Text("  ctrl+t abre o seletor em qualquer página", style="$muted")),
               Text(f"modo de cor do terminal: {color_mode()} (set_color_mode muda)", style="$muted"))


update = Update()


@update.key("enter", " ", help="abre o seletor")
def pick(state):
    return state, pick_theme()


@update.on(Click, target="pick-theme")
def click(state):
    return state, pick_theme()


PAGE = Page("Temas", "App", "os temas da lib e o seletor com prévia", view, '''
App(model, update, view, theme="nord", theme_key="ctrl+t")
return m, pick_theme()       # prévia ao passar; Picked("theme", nome) no fim
Theme("meu", bg="#101010", primary="#ff8800", ...)
color_mode()        # "truecolor", "256", "16" ou "none"; set_color_mode("256")
''', update=update)
