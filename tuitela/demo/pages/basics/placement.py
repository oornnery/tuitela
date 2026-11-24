"""More layout: Wrap, Padding, Align, a sliding drawer (Overlay slide) and a Table with draggable rows."""

from __future__ import annotations

from .... import (
    Box,
    Button,
    Click,
    Key,
    List,
    ListState,
    Model,
    Panel,
    TableState,
    Text,
    Tween,
    Update,
    clamp,
    col,
    ease_out,
    focus,
    layers,
    reorder,
    row,
)
from ....layout.box import Padding
from ....layout.overlay import Overlay
from ....layout.stack import Align, Wrap
from ....widgets.data.table import Table
from ...page import Ctx, Page

TAGS = ("python", "terminal", "tui", "elm", "layout", "wrap", "chips", "fast", "pure", "no deps", "themes")
COLUMNS = ("task", "owner", "days")
SLIDE_FRAMES = 12
DRAWER_WIDTH = 24
WRAP_WIDTH = 36
DRAWER_ITEMS = ("Inbox", "Today", "Upcoming", "Archive")


class State(Model):
    tasks: TableState = TableState(COLUMNS, (("write docs", "ana", "2"), ("fix the bug", "bob", "1"),
                                             ("ship it", "cid", "3"), ("celebrate", "all", "1")), draggable=True)
    drawer: bool = False
    places: ListState = ListState(DRAWER_ITEMS)
    slide: Tween = Tween(0.0, 0.0)  # 0 closed, 1 open: it moves by itself (`started`)


def drawer(s: State) -> Overlay:
    """Drawn while it slides or stays open; at 0 the Overlay draws nothing."""
    items = List(s.places, on_select=pick_place)
    menu = Panel(items, title="drawer", style="on $surface", width=DRAWER_WIDTH)
    return Overlay(menu, align="left", valign="top", margin=0, slide=s.slide, shadow=True)


def view(s: State, ctx: Ctx):
    chips = Wrap(*(Text(f" {t} ", style="$bg on $primary", wrap=False) for t in TAGS), gap=1, line_gap=1)
    page = col(
        row(
            Panel(chips, title="Wrap", width=WRAP_WIDTH),
            Panel(Box(Padding(Text("padded (1, 2)"), (1, 2)), style="on $surface"), title="Padding"),
            Panel(Align(Text("right, bottom", style="$primary"), "right", "bottom"), title="Align", grow=1),
            gap=1,
        ),
        Panel(Table(s.tasks, id="tasks"), title="Table (drag the rows, or shift+↑/↓)"),
        row(Button("toggle drawer (d)", on_click=toggle),
            Text(f"  picked: {s.places.current.lower()}", style="$muted")),
        gap=1,
    )
    return layers(page, drawer(s))


update = Update()


@update.key("d", help="drawer")
def toggle(s: State):
    opening = not s.drawer
    slide = Tween(1.0 - opening, float(opening), frames=SLIDE_FRAMES, ease=ease_out).started()
    return s.set(drawer=opening, slide=slide), focus("places" if opening else "tasks")


def pick_place(s: State, _place: str):
    return toggle(s)


@update.key("esc", help="close", when="drawer")
def close_drawer(s: State):
    return toggle(s)


@update.on(Click, when="drawer")
def click_outside(s: State):
    """A click outside the drawer (on no widget) closes it."""
    return toggle(s)


@update.key("shift+up", "shift+down", help="move row", unless="drawer")
def shift_row(s: State, key: Key) -> State:
    tasks = s.tasks
    dst = clamp(tasks.index + (1 if key.name == "shift+down" else -1), 0, len(tasks) - 1)
    return s.set(tasks=tasks.set(rows=reorder(tasks.rows, tasks.index, dst), sort=None, index=dst))


PAGE = Page("Layout extras", "Basics", "Wrap, Padding, Align, a sliding drawer and draggable table rows", view, '''
Wrap(*chips, gap=1)      Padding(child, (1, 2))      Align(child, "right", "bottom")
Overlay(menu, align="left", slide=m.slide)   # Tween(0, 1, frames=12).started()
Table(m.tasks)      # tasks: TableState(cols, rows, draggable=True): drag the rows
''', State(), update)
