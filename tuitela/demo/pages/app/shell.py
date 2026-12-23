"""Shell: the frame of a desktop-like app. A menu bar on top; a sidebar with the name, grouped places and items pinned
at its bottom, which folds to icons; over the page, a toolbar with fold, back, forward, the path and a search field."""

from __future__ import annotations

from functools import partial

from .... import (
    Box,
    Breadcrumbs,
    Clickable,
    Col,
    Dock,
    Field,
    Fit,
    Input,
    Menu,
    Model,
    Row,
    Rule,
    Spacer,
    Text,
    Update,
    fx,
)
from ...page import Page

MARK = "▀▀█▀▀\n  █  "
PLACES = {"Home": "▄███▄\n██▀██", "History": "▄█▀█▄\n▀█▄▄▀", "Contacts": " ███ \n▄▄▄▄▄"}  # icons of 5 by 4 pixels
LIT = "bold $primary on $surface"  # the open place
PINNED = {"Settings": "✦", "Shortcuts": "?"}
BAR = (("File", (("Settings", ""),)), ("View", (("Sidebar", "ctrl+b"), ("Search", "ctrl+k"))),
       ("Go", (("Home", ""), None, ("Back", "alt+left"), ("Forward", "alt+right"))))
SIDEBAR = 24  # columns of the sidebar
RAIL = 9  # and folded to its icons
SEARCH = 26  # columns of the search field
TOOLBAR = 58  # columns from which the toolbar has room for the path and the whole field
ROWS = 18  # of the whole shell: the pinned items stay at the bottom of the sidebar


class State(Model):
    trail: tuple[str, ...] = ("Home",)  # the places opened, in order
    at: int = 0  # where in the trail the page is: back and forward move it
    query: Field = Field()
    sidebar: bool = True  # False: folded to its icons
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


ACTIONS = {"Sidebar": toggle_sidebar, "Search": search, "Back": back, "Forward": forward}


def run(s: State, label: str):
    """An item of the menu bar: an action or a place."""
    return ACTIONS[label](s) if label in ACTIONS else open_place(s, label)


def to_part(s: State, i: int) -> State:
    """A part of the path: the first goes home."""
    return open_place(s, "Home") if i == 0 else s


def button(label: str, on_click, tip: str, on: bool = True) -> Clickable:
    return Clickable(Text(label, style=None if on else "$muted"), on_click=on_click, tip=tip)


def toolbar(s: State) -> Fit:
    """Without room for all of it the path goes (the page shows its name) and the field takes what is left."""
    bell = Clickable(Text(f"♪ {s.alerts}" if s.alerts else "♪", style="$warning" if s.alerts else "$muted"),
                     on_click=read_alerts, tip="mark as read")
    buttons = (button("◧", toggle_sidebar, "sidebar (ctrl+b)"), Text("│", style="$border"),
               button("←", back, "back", s.at > 0), button("→", forward, "forward", s.at < len(s.trail) - 1))
    find = partial(Input, s.query, prefix="⌕ ", look="filled")
    return Fit({0: Row(*buttons, find(placeholder="Search…", grow=1), bell, gap=1),
                TOOLBAR: Row(*buttons, Breadcrumbs(("Acme", s.place), on_pick=to_part, key="path"), Spacer(),
                             find(placeholder="Search or call…", suffix="ctrl+k", width=SEARCH), bell, gap=1)})


def entry(s: State, name: str, label: str | Row, style: str | None = None) -> Clickable:
    """A place of the sidebar or of the rail, lit while it is open."""
    return Clickable(Box(label, padding=(0, 1), style=LIT if name == s.place else style), on_click=open_place,
                     value=name, tip=name)


def sidebar(s: State) -> Box:
    name = Col(Text("ACME", style="bold $primary"), Text("v1.2", style="$muted"))
    return Box(Col(Row(Text(MARK, style="$primary"), name, gap=2), Rule(),
                   Text("PLATFORM", style="$muted"), *(entry(s, name, Row(name, Spacer())) for name in PLACES),
                   Spacer(), *(entry(s, name, Row(f"{icon} {name}", Spacer())) for name, icon in PINNED.items()),
                   Rule(), status("Engine active")),
               border=True, width=SIDEBAR)


def rail(s: State) -> Box:
    """The sidebar folded: an icon for each place, the open one lit."""
    places = [entry(s, name, icon) for name, icon in PLACES.items()]
    pinned = [entry(s, name, f"  {icon}  ", "$muted") for name, icon in PINNED.items()]
    return Box(Col(Box(Text(MARK, style="$primary"), padding=(0, 1)), Rule(), Col(*places, gap=1), Spacer(), *pinned),
               border=True, width=RAIL)


def view(s: State):
    page = Box(Col(Text(s.place, style="bold"), Text(f"trail: {' › '.join(s.trail[: s.at + 1])}", style="$muted"),
                   Text(f"search: {s.query.value or '-'}", style="$muted")), border=True, padding=(0, 1), grow=1)
    return Dock(Col(toolbar(s), page, gap=1), top=Menu(BAR, horizontal=True, on_pick=run, key="bar"),
                left=sidebar(s) if s.sidebar else rail(s), gap=1, height=ROWS)


PAGE = Page("Shell", "App", "a menu bar, a sidebar that folds to icons and a toolbar over the page", view, '''
Dock(Col(toolbar, page, gap=1), top=bar, left=sidebar if m.open else rail, gap=1)
bar = Menu((("File", ("Settings",)), ("Go", ("Home",))), horizontal=True, on_pick=run)
sidebar = Col(name, Rule(), *places, Spacer(), *pinned)         # pinned at the bottom
rail = Col(mark, Rule(), Col(*icons, gap=1), Spacer(), *pinned)
icon = Clickable(Text("▄███▄\\n██▀██"), on_click=open_place, value="Home", tip="Home")
toolbar = Row(fold, back, forward, path, Spacer(), find, gap=1)
path = Breadcrumbs(("Acme", m.place), on_pick=to_part)          # each part is a link
find = Input(m.query, prefix="⌕ ", placeholder="Search…", suffix="ctrl+k", width=26)
@update.key("ctrl+k", help="search", keep=True)    # kept while a field has the focus
def focus_search(m): return m, fx.focus("query")
''', State(), update)
