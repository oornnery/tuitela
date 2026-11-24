"""Tabs: Tabs with content per tab and a Paginator to switch pages inside a tab."""

from __future__ import annotations

from .... import BarChart, Click, Model, Paginator, Panel, Tabs, Text, Update, col, row
from ...page import Ctx, Page

LABELS = ("Summary", "Numbers", "Notes")
NOTES = ("Tabs takes two lines: the labels and the bar under the active tab.",
         "The state is just an integer in the model: the active tab.",
         "Clicking the labels also switches tabs.")


class State(Model):
    tab: int = 0
    note: int = 0


def view(s: State, ctx: Ctx):
    if s.tab == 0:
        body = col(Text("Each tab shows different content.", style="bold"),
                   Text("Use ←/→ or click the labels above.", style="$muted"), gap=1)
    elif s.tab == 1:
        body = BarChart([("jan", 40), ("feb", 65), ("mar", 52), ("apr", 88)], maximum=100)
    else:
        pager = row(Paginator(s.note, len(NOTES), id="notes"), Text("   n or click a dot", style="$muted"))
        body = col(Text(NOTES[s.note]), pager, gap=1)
    return col(Tabs(LABELS, s.tab, id="tabs"), Panel(body, title=LABELS[s.tab], focused=ctx.focused, grow=1), grow=1)


update = Update()


@update.key("right", "l", "tab", help="next tab")
def next_tab(s: State) -> State:
    return s.set(tab=(s.tab + 1) % len(LABELS))


@update.key("left", "h", "shift+tab", help="previous tab")
def prev_tab(s: State) -> State:
    return s.set(tab=(s.tab - 1) % len(LABELS))


@update.key("n", help="next note", when=lambda s: s.tab == 2)
def next_note(s: State) -> State:
    return s.set(note=(s.note + 1) % len(NOTES))


@update.on(Click, target=("notes", int))
def click_note(s: State, msg: Click) -> State:
    return s.set(note=msg.target[1])


@update.on(Click, target=("tabs", int))
def click_tab(s: State, msg: Click) -> State:
    return s.set(tab=msg.target[1])


PAGE = Page("Tabs", "Data", "Tabs with content per tab and Paginator", view, '''
Tabs(("Summary", "Numbers", "Notes"), m.tab, id="tabs")
@update.on(Click, target=("tabs", int))        # click on a label
Paginator(m.page, total, id="pages")         Paginator(m.page, total, kind="numbers")
''', State(), update)
