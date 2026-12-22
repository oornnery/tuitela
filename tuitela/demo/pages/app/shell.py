"""Shell: the frame of a desktop-like app. A Header with buttons before the title, a search field in the middle
and a status and actions at the right; a sidebar with grouped places and items pinned at its bottom."""

from __future__ import annotations

from .... import (
    Box,
    Clickable,
    Col,
    Dock,
    Field,
    Header,
    Input,
    List,
    ListGroup,
    Model,
    Spacer,
    Text,
    Update,
    fx,
)
from ...page import Page

PLACES = ("Home", "History", "Contacts")
PINNED = ("Settings", "Shortcuts")
SIDEBAR = 26  # columns of the sidebar
SEARCH = 28  # columns of the search field
ROWS = 16  # of the whole shell: the pinned items stay at the bottom of the sidebar


class State(Model):
    trail: tuple[str, ...] = ("Home",)  # the places opened, in order
    at: int = 0  # where in the trail the page is: back and forward move it
    query: Field = Field()
    sidebar: bool = True
    alerts: int = 2

    @property
    def place(self) -> str:
        return self.trail[self.at]


def open_place(s: State, place: str) -> State:
    if place == s.place:
        return s
    return s.set(trail=(*s.trail[: s.at + 1], place), at=s.at + 1)


def toggle_sidebar(s: State) -> State:
    return s.set(sidebar=not s.sidebar)


def read_alerts(s: State) -> State:
    return s.set(alerts=0)


update = Update()


@update.key("alt+left", help="back")
def back(s: State) -> State:
    return s.set(at=max(0, s.at - 1))


@update.key("alt+right", help="forward")
def forward(s: State) -> State:
    return s.set(at=min(len(s.trail) - 1, s.at + 1))


@update.key("ctrl+k", help="search", keep=True)
def search(s: State):
    return s, fx.focus("query")


update.key("ctrl+b", help="sidebar", keep=True)(toggle_sidebar)


def status(label: str) -> Text:
    """A status: a dot in `$success` before the label."""
    return Text(("● ", "$success"), label, wrap=False)


def header(s: State) -> Header:
    left = (Clickable(Text("◧"), on_click=toggle_sidebar, tip="sidebar (ctrl+b)"),
            Clickable(Text("←"), on_click=back, tip="back"), Clickable(Text("→"), on_click=forward, tip="forward"))
    bell = Clickable(Text(f"♪ {s.alerts}" if s.alerts else "♪", style="$warning" if s.alerts else "$muted"),
                     on_click=read_alerts, tip="mark as read")
    return Header(s.place, left=left,
                  center=Input(s.query, prefix="⌕ ", placeholder="Search or call…", suffix="ctrl+k", look="filled",
                               width=SEARCH),
                  right=(status("Engine active"), bell))


def sidebar(s: State) -> Box:
    accounts = Box(Col(status("3 of 3 accounts ready"), Text("3/3 accounts", style="$muted")), border=True)
    return Box(Col(List((ListGroup("Platform"), *PLACES), on_pick=open_place, key="places"), Spacer(),
                   List(PINNED, on_pick=open_place, key="pinned"), accounts, width=SIDEBAR), border=True)


def view(s: State):
    body = Box(Col(Text(s.place, style="bold"), Text(f"trail: {' › '.join(s.trail[: s.at + 1])}", style="$muted"),
                   Text(f"search: {s.query.value or '-'}", style="$muted")), border=True, padding=(0, 1))
    return Dock(body, top=header(s), left=sidebar(s) if s.sidebar else None, gap=(0, 1), height=ROWS)


PAGE = Page("Shell", "App", "a header with slots, a search field with its key, a status and a sidebar", view, '''
Header("Home", left=(back, forward), center=find, right=(status, bell))
back = Clickable(Text("←"), on_click=go_back, tip="back")       # a button of one cell
find = Input(m.query, prefix="⌕ ", placeholder="Search…", suffix="ctrl+k", width=28)
status = Text(("● ", "$success"), "Engine active")              # a dot, then a label
Text("3 new", badge="primary")                                  # a chip of the color

@update.key("ctrl+k", help="search", keep=True)    # kept while a field has the focus
def focus_search(m): return m, fx.focus("query")

places = List((ListGroup("Platform"), "Home", "History"), on_pick=open_place)
Col(places, Spacer(), List(("Settings", "Shortcuts")))          # pinned at the bottom
''', State(), update)
