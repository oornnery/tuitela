"""Tabs: Tabs with the active tab's page under them (body=), in their looks (line, box, pill, vertical), and a
Paginator to switch pages inside a tab."""

from __future__ import annotations

from .... import BarChart, Col, Model, Paginator, Row, Tabs, Text, Update
from ...page import Page

LABELS = ("Summary", "Numbers", "Notes")
NOTES_TAB = 2
LOOKS_GAP = 6  # columns between the samples of the other looks
NOTES = ('look="box" opens the active tab into its page: body= is what goes under the tabs.',
         "The state is an integer in the model: the active tab; on_change sets it.",
         "Clicking the labels also switches tabs; vertical tabs move with ↑/↓.")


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


def page(s: State):
    """The active tab's page: only this one is built."""
    if s.tab == 0:
        return Col(Text("Each tab shows different content.", style="bold"),
                   Text("Use ←/→ on the tabs or click the labels above.", style="$muted"), gap=1)
    if s.tab == 1:
        return BarChart([("jan", 40), ("feb", 65), ("mar", 52), ("apr", 88)], maximum=100)
    return Col(Text(NOTES[s.note]),
               Row(Paginator(s.note, len(NOTES), on_change=set_note), Text("   "),
                   Paginator(s.note, len(NOTES), kind="numbers", on_change=set_note),
                   Text("   n, ←/→ on the dots or a click", style="$muted")), gap=1)


def view(s: State):
    yield Tabs(LABELS, s.tab, on_change=set_tab, body=page(s), look="box")
    with Row(gap=LOOKS_GAP):
        with Col():
            yield Text('look="line" (the default)', style="$muted")
            yield Tabs(LABELS, s.tab, on_change=set_tab)
        with Col(gap=1):
            yield Text('look="pill"', style="$muted")
            yield Tabs(LABELS, s.tab, on_change=set_tab, look="pill")
        with Col():
            yield Text("vertical=True", style="$muted")
            yield Tabs(LABELS, s.tab, on_change=set_tab, vertical=True)


update = Update()


@update.key("n", help="next note", when="on_notes")
def next_note(s: State) -> State:
    return s.set(note=(s.note + 1) % len(NOTES))


PAGE = Page("Tabs", "Data", "Tabs with their page, in four looks, and Paginator", view, '''
Tabs(("Summary", "Numbers", "Notes"), m.tab, on_change=set_tab)   # set_tab(m, index)
Tabs(LABELS, m.tab, on_change=set_tab, body=page(m), look="box")  # the page joined
Tabs(LABELS, m.tab, look="pill")      Tabs(LABELS, m.tab, vertical=True)   # a sidebar
Paginator(m.page, total, on_change=set_page)     # ●○○; kind="numbers": 2/5
''', State(), update)
