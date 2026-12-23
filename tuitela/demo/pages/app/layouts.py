"""Layouts: eight ways to arrange a whole screen (←/→ changes it). Each one says what it does without room: n draws
it in 44 columns, where most show one pane at a time."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from .... import (
    BarChart,
    Box,
    Center,
    Col,
    Dock,
    Field,
    Fit,
    Grid,
    Input,
    Model,
    Panel,
    Row,
    Spacer,
    Sparkline,
    SplitPane,
    Stepper,
    Switch,
    Tabs,
    Text,
    Update,
    Viewport,
)
from ....widget import Node
from ...page import Page

ROWS = 14  # of the screen drawn: all of them have the same height, so nothing jumps
NARROW = 44  # columns of the narrow screen
ROOM = 70  # columns from which a layout shows its panes side by side
SIDE = 18  # columns of a side pane
READING = 48  # columns of a text or a form that is read in the middle
LOAD = (3, 5, 4, 8, 6, 9, 7, 8, 5, 6, 4, 2) * 3


class State(Model):
    layout: int = 0
    pane: int = 0  # the one a narrow screen shows
    narrow: bool = False
    draft: Field = Field()


def pick_layout(s: State, i: int) -> State:
    return s.set(layout=i, pane=0)


def pick_pane(s: State, i: int) -> State:
    return s.set(pane=i)


def set_narrow(s: State, narrow: bool) -> State:
    return s.set(narrow=narrow)


update = Update()


@update.key("n", help="narrow screen")
def toggle_narrow(s: State) -> State:
    return s.set(narrow=not s.narrow)


# ---------------------------------------------------------------- pieces


def pane(title: str, *lines: str, **layout) -> Panel:
    return Panel(Col(*(Text(line, style="$muted", wrap=False) for line in lines)), title=title, **layout)


def one_at_a_time(s: State, **panes: Node) -> Tabs:
    """The panes of a narrow screen: a tab for each, the open one below."""
    i = min(s.pane, len(panes) - 1)
    return Tabs(tuple(panes), i, on_change=pick_pane, body=tuple(panes.values())[i], key="panes", grow=1)


def reads(title: str, key: str, *lines: str) -> Panel:
    """A pane that takes the focus: ctrl+arrows move the dividers around it."""
    text = Col(*(Text(line, style="$muted", wrap=False) for line in lines))
    return Panel(Viewport(text, focusable=True, scrollbar=False, key=key), title=title, grow=1)


def places(**layout) -> Panel:
    return pane("places", "Inbox", "Today", "Archive", "", "Settings", **layout)


# ---------------------------------------------------------------- the layouts


def sidebar(s: State) -> Node:
    page = pane("page", "what the marked place holds", grow=1)
    bar, keys = Text("app · Inbox", style="bold $primary"), Text("? help · q quit", style="$muted")
    return Fit({0: Dock(one_at_a_time(s, page=page, places=places(grow=1)), top=bar, bottom=keys),
                ROOM: Dock(page, top=bar, left=places(width=SIDE), bottom=keys)})


def master_detail(s: State) -> Node:
    items = pane("messages", "Ana     lunch?", "Bruno   invoice", "Carla   photos", grow=1)
    detail = pane("Ana", "lunch?", "", "Are you free at noon?", grow=2)
    return Fit({0: one_at_a_time(s, messages=items, open=detail), ROOM: Row(items, detail, gap=1)})


def workbench(s: State) -> Node:
    files = pane("files", "src/", "  app.py", "  view.py", "tests/", grow=1)
    editor = reads("app.py", "editor", "def view(m):", '    yield Text("hello")')
    shell = reads("terminal", "shell", "$ pytest -q", "12 passed")
    return Fit({0: one_at_a_time(s, files=files, editor=editor, terminal=shell),
                ROOM: SplitPane(files, SplitPane(editor, shell, vertical=True, ratio=0.65, key="rows"), ratio=0.25,
                                key="columns")})


def dashboard(_s: State) -> Node:
    tiles = [Panel(Text(value, style="bold $primary"), title=name)
             for name, value in (("users", "1,204"), ("orders", "318"), ("errors", "2"))]
    return Col(Grid(*tiles, columns=len(tiles), gap=1),
               Grid(Panel(Sparkline(LOAD, height=3), title="load"),
                    Panel(BarChart((("north", 8), ("south", 5), ("west", 3))), title="regions"), min_cell=36, gap=1))


def conversation(s: State) -> Node:
    messages = Col(Spacer(), Text("you   why does it fail?", style="$primary"),
                   Text("bot   the file is empty: line 12"), Text(""), grow=1)
    talk = Dock(messages, bottom=Input(s.draft, look="box", placeholder="write a message"), grow=1)
    context = pane("context", "branch main", "2 files", "", "$0.02", width=SIDE)
    return Fit({0: talk, ROOM: Row(talk, context, gap=1)})


def board(s: State) -> Node:
    todo = pane("todo", "write the docs", "draw the logo", grow=1)
    doing = pane("doing", "fix the parser", grow=1)
    done = pane("done", "first release", "CI", grow=1)
    return Fit({0: one_at_a_time(s, todo=todo, doing=doing, done=done), ROOM: Row(todo, doing, done, gap=1)})


def steps(_s: State) -> Node:
    form = Panel(Col(Text("Where should it be installed?"), Text("~/apps", style="$primary"), Text(""),
                     Row(Text("‹ back", style="$muted"), Spacer(), Text("next ›", style="bold $primary"))),
                 title="folder", padding=(1, 2))
    return Center(Col(Stepper(("name", "folder", "finish"), 1), form, gap=1, width=READING))


def reading(_s: State) -> Node:
    text = ("One column in the middle, no wider than a line the eye follows with ease. Everything else waits for a "
            "key: a list, a search, the settings.")
    return Center(Box(Col(Text("A calm page", style="bold"), Text(text), gap=1), width=READING))


LAYOUTS: dict[str, tuple[Callable[[State], Node], str]] = {
    "Sidebar": (sidebar, "few places, one page: mail, settings, a gallery"),
    "Detail": (master_detail, "a list and the marked item: messages, files, tickets"),
    "Workbench": (workbench, "panes the user resizes: editors, database clients"),
    "Dashboard": (dashboard, "numbers first, charts below: monitors, reports"),
    "Chat": (conversation, "the newest at the bottom, the field under it: chats, agents, consoles"),
    "Board": (board, "columns of equal weight: tasks by state"),
    "Steps": (steps, "one question at a time: installers, sign-ups"),
    "Reading": (reading, "nothing beside the text: notes, articles, focus mode"),
}


def view(s: State):
    draw, use = tuple(LAYOUTS.values())[s.layout]
    yield Tabs(tuple(LAYOUTS), s.layout, on_change=pick_layout, key="layouts")
    with Row(gap=2):
        yield Text(use, style="$muted", grow=1)
        yield Switch(s.narrow, "narrow", on_change=set_narrow)
    screen = Box(Fit({0: partial(draw, s)}), border=True, border_style="$border", height=ROWS)
    yield Row(Col(screen, width=NARROW)) if s.narrow else screen


PAGE = Page("Layouts", "App", "eight ways to arrange a whole screen, wide and narrow", view, '''
# wide: panes side by side. narrow: one at a time, a tab for each
Fit({0: Tabs(("list", "open"), m.pane, body=(items, detail)[m.pane], on_change=show),
     70: wide})
Dock(page, top=bar, left=places, bottom=Footer())                       # Sidebar
Row(Col(items, grow=1), Col(detail, grow=2), gap=1)                     # Detail
SplitPane(files, SplitPane(editor, shell, vertical=True), ratio=0.25)   # Workbench
Col(Grid(*tiles, columns=3, gap=1), Grid(*charts, min_cell=36, gap=1))  # Dashboard
Dock(Viewport(messages, anchor="bottom"), bottom=Input(m.draft))        # Chat
Row(todo, doing, done, gap=1)                                           # Board
Center(Col(Stepper(names, m.step), form, gap=1, width=48))              # Steps
Center(Box(text, width=48))                                             # Reading
''', State(), update)
