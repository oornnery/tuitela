"""More layout: wrap, padding, Align, the title and the subtitle of a Box on the side `t` picks, a dim Panel and a
filled one, a sliding drawer (Align slide) and a Table with draggable rows."""

from __future__ import annotations

from typing import get_args

from .... import (
    Box,
    Button,
    Click,
    Col,
    Key,
    Layers,
    List,
    ListState,
    Model,
    Panel,
    Row,
    TableState,
    Text,
    Tween,
    Update,
    Wrap,
    clamp,
    fx,
    move,
)
from ....layout.stack import Align
from ....render.options import Side
from ....widgets.data.table import Table
from ...page import Page

TAGS = ("python", "terminal", "tui", "elm", "layout", "wrap", "chips", "fast", "pure", "no deps", "themes")
COLUMNS = ("task", "owner", "days")
SLIDE_FRAMES = 12
DRAWER_WIDTH = 24
WRAP_WIDTH = 36
DRAWER_ITEMS = ("Inbox", "Today", "Upcoming", "Archive")
SIDES: tuple[Side, ...] = get_args(Side)  # where the title and the subtitle of a Box go


class State(Model):
    tasks: TableState = TableState(COLUMNS, (("write docs", "ana", "2"), ("fix the bug", "bob", "1"),
                                             ("ship it", "cid", "3"), ("celebrate", "all", "1")), draggable=True)
    drawer: bool = False
    places: ListState = ListState(DRAWER_ITEMS)
    slide: Tween = Tween(0.0, 0.0)  # 0 closed, 1 open: it moves by itself (`started`)
    side: Side = "left"


def drawer(s: State) -> Align:
    """Drawn while it slides or stays open; at 0 the Align draws nothing."""
    items = List(s.places, on_pick=pick_place)
    menu = Panel(items, title="drawer", style="on $surface", width=DRAWER_WIDTH)
    return Align(menu, "left", "top", slide=s.slide, shadow=True)


def page(s: State):
    with Col(gap=1):
        with Row(gap=1):
            with Panel(title="wrap", width=WRAP_WIDTH), Wrap(gap=1, line_gap=1):
                for t in TAGS:
                    yield Text(f" {t} ", style="$bg on $primary", wrap=False)
            with Panel(title="Padding"):
                yield Box(Text("padded (1, 2)"), padding=(1, 2), style="on $surface")
            with Panel(title="Align", grow=1):
                yield Align(Text("right, bottom", style="$primary"), "right", "bottom")
        with Row(gap=1):
            yield Box(Text(f'title_align="{s.side}"  (t: next)', align="center"), border=True,
                      border_style="$border", title="title", title_align=s.side, subtitle="subtitle",
                      subtitle_align=s.side, grow=2)
            yield Panel(Text("dim=True", align="center"), title="dim", dim=True, grow=1)
            yield Panel(Text("on $surface", align="center"), title="filled", style="on $surface", grow=1)
        with Panel(title="Table (drag the rows, or shift+↑/↓)"):
            yield Table(s.tasks, id="tasks")
        with Row():
            yield Button("toggle drawer (d)", on_click=toggle)
            yield Text(f"  picked: {s.places.current.lower()}", style="$muted")


def view(s: State):
    with Layers():
        yield page(s)
        yield drawer(s)


update = Update()


@update.key("d", help="drawer")
def toggle(s: State):
    opening = not s.drawer
    slide = Tween(1.0 - opening, float(opening), frames=SLIDE_FRAMES, ease="out").started()
    return s.set(drawer=opening, slide=slide), fx.focus("places" if opening else "tasks")


def pick_place(s: State, _place: str):
    return toggle(s)


@update.key("t", help="title side", unless="drawer")
def next_side(s: State) -> State:
    return s.set(side=SIDES[(SIDES.index(s.side) + 1) % len(SIDES)])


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
    return s.set(tasks=tasks.set(rows=move(tasks.rows, tasks.index, to=dst)[0], sort=None, index=dst))


ABOUT = "wrap, padding, Align, box titles and subtitles, dim and filled panels, a drawer and draggable rows"
PAGE = Page("Layout extras", "Basics", ABOUT, view, '''
Wrap(*chips, gap=1)   Box(child, padding=(1, 2))   Align(child, "right", "bottom")
Center(child)                        # Align(child, "center", "middle")
Box(child, border=True, title="title", title_align="center")    Panel(child, dim=True)
Panel(child, title="Files", subtitle="9 of 459")    Panel(child, style="on $surface")
Layers(page, Align(menu, "left", slide=m.slide))   # Tween(0, 1, frames=12).started()
Table(m.tasks)      # tasks: TableState(cols, rows, draggable=True): drag the rows
''', State(), update)
