"""Tabs: Tabs with content per tab and a Paginator to switch pages inside a tab."""

from __future__ import annotations

from .... import BarChart, Col, Model, Node, Paginator, Panel, Row, Tabs, Text, Update
from ...page import Page

LABELS = ("Summary", "Numbers", "Notes")
NOTES_TAB = 2
NOTES = ("Tabs takes two lines: the labels and the bar under the active tab.",
         "The state is an integer in the model: the active tab; on_change sets it.",
         "Clicking the labels also switches tabs.")


class State(Model):
    tab: int = 0
    note: int = 0

    @property
    def on_notes(self) -> bool:
        return self.tab == NOTES_TAB


def set_tab(s: State, tab: int) -> State:
    return s.set(tab=tab)


def set_note(s: State, note: int) -> State:
    return s.set(note=note)


def view(s: State):
    body: Node
    if s.tab == 0:
        body = Col(Text("Each tab shows different content.", style="bold"),
                   Text("Use ←/→ on the tabs or click the labels above.", style="$muted"), gap=1)
    elif s.tab == 1:
        body = BarChart([("jan", 40), ("feb", 65), ("mar", 52), ("apr", 88)], maximum=100)
    else:
        pager = Row(Paginator(s.note, len(NOTES), on_change=set_note),
                    Text("   n, ←/→ on the dots or a click", style="$muted"))
        body = Col(Text(NOTES[s.note]), pager, gap=1)
    return Col(Tabs(LABELS, s.tab, on_change=set_tab), Panel(body, title=LABELS[s.tab], grow=1), grow=1)


update = Update()


@update.key("n", help="next note", when="on_notes")
def next_note(s: State) -> State:
    return s.set(note=(s.note + 1) % len(NOTES))


PAGE = Page("Tabs", "Data", "Tabs with content per tab and Paginator", view, '''
Tabs(("Summary", "Numbers", "Notes"), m.tab, on_change=set_tab)   # set_tab(m, index)
Paginator(m.page, total, on_change=set_page)     # ●○○; kind="numbers": 2/5
''', State(), update)
