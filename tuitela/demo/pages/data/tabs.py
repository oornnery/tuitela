"""Tabs: one Tabs with the active tab's page under it (body=), whose look (line, box, pill) and orientation change
live with a key, and a Paginator to switch pages inside a tab."""

from __future__ import annotations

from typing import get_args

from .... import BarChart, Clickable, Col, Model, Paginator, Row, Tabs, Text, Update
from ....render.options import TabsLook
from ...page import Page

LABELS = ("Summary", "Numbers", "Notes")
NOTES_TAB = 2
MANY = tuple(f"File {n}.py" for n in range(1, 13))  # more tabs than the row holds: it scrolls
LOOKS: tuple[TabsLook, ...] = get_args(TabsLook)
NOTES = ('look="box" opens the active tab into its page: body= is what goes under the tabs.',
         "The state is an integer in the model: the active tab; on_change sets it.",
         "Clicking the labels also switches tabs; vertical tabs move with ↑/↓.")


class State(Model):
    tab: int = 0
    note: int = 0
    look: TabsLook = "box"
    vertical: bool = False
    files: tuple[str, ...] = MANY
    file: int = 0

    @property
    def on_notes(self) -> bool:
        return self.tab == NOTES_TAB


def set_tab(s: State, tab: int) -> State:
    return s.set(tab=tab)


def set_file(s: State, file: int) -> State:
    return s.set(file=file)


def new_file(s: State) -> State:
    return s.set(files=(*s.files, f"File {len(s.files) + 1}.py"), file=len(s.files))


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
    yield Text(f'look="{s.look}"  vertical={s.vertical}  (o: next look · v: vertical)', style="$muted")
    yield Tabs(LABELS, s.tab, on_change=set_tab, body=page(s), look=s.look, vertical=s.vertical)
    yield Text("More tabs than fit scroll to keep the active one in sight; ‹ › mark the hidden ones:", style="$muted")
    yield Tabs(s.files, s.file, on_change=set_file, look="line",
               trailing=Clickable(Text("+", style="$primary"), on_click=new_file, tip="new file"))


update = Update()


@update.key("n", help="next note", when="on_notes")
def next_note(s: State) -> State:
    return s.set(note=(s.note + 1) % len(NOTES))


@update.key("o", help="next look: line, box, pill")
def next_look(s: State) -> State:
    return s.set(look=LOOKS[(LOOKS.index(s.look) + 1) % len(LOOKS)])


@update.key("v", help="vertical")
def toggle_vertical(s: State) -> State:
    return s.set(vertical=not s.vertical)


PAGE = Page("Tabs", "Data", "Tabs with their page, in three looks or vertical, and Paginator", view, '''
Tabs(("Summary", "Numbers", "Notes"), m.tab, on_change=set_tab)   # set_tab(m, index)
Tabs(LABELS, m.tab, on_change=set_tab, body=page(m), look="box")  # the page joined
Tabs(LABELS, m.tab, look="pill")      Tabs(LABELS, m.tab, vertical=True)   # a sidebar
Tabs(FILES, m.file, on_change=set_file)   # too many to fit: scrolls, ‹ › mark more
Tabs(FILES, m.file, trailing=Clickable(Text("+"), on_click=new_file))  # at the end
Paginator(m.page, total, on_change=set_page)     # ●○○; kind="numbers": 2/5
''', State(), update)
