"""More layout: Wrap, Padding, Align, a sliding drawer (Overlay slide) and a Table with draggable rows."""

from __future__ import annotations

from .... import (
    Box,
    Button,
    Click,
    Drag,
    Key,
    ListView,
    Model,
    MouseMove,
    Panel,
    Release,
    Text,
    Tween,
    Update,
    clamp,
    col,
    drag_ghost,
    ease_out,
    layers,
    reorder,
    row,
)
from ....layout.box import Padding
from ....layout.overlay import Overlay
from ....layout.stack import Align, Wrap
from ....widgets.lists import Table
from ...page import Ctx, Page, Tick

TAGS = ("python", "terminal", "tui", "elm", "layout", "wrap", "chips", "fast", "pure", "no deps", "themes")
COLUMNS = ("task", "owner", "days")
SLIDE_FRAMES = 12
DRAWER_WIDTH = 24
WRAP_WIDTH = 36
DRAWER_ITEMS = ("Inbox", "Today", "Upcoming", "Archive")
MOUSE = (Click, MouseMove, Release)
STEPS = {"up": -1, "k": -1, "down": 1, "j": 1}


class State(Model):
    rows: tuple = (("write docs", "ana", "2"), ("fix the bug", "bob", "1"), ("ship it", "cid", "3"),
                   ("celebrate", "all", "1"))
    row: int = 0  # the selected table row
    drag: Drag = Drag(accepts=("tasks",))
    drawer: bool = False
    place: int = 0  # the drawer item
    slide: Tween = Tween(0.0, 0.0, frames=SLIDE_FRAMES, ease=ease_out)  # 0 closed, 1 open
    frame: int = 0


def drawer(s: State):
    progress = s.slide.value(s.frame)
    if progress <= 0.0 and not s.drawer:
        return None
    items = ListView(DRAWER_ITEMS, s.place, focused=s.drawer, id="place")
    menu = Panel(items, title="drawer", style="on $surface", width=DRAWER_WIDTH, focused=s.drawer)
    return Overlay(menu, align="left", valign="top", margin=0, slide=progress, shadow=True)


def ghost(s: State):
    return drag_ghost(s.drag, s.rows[s.drag.source[1]][0]) if s.drag.active else None


def view(s: State, ctx: Ctx):
    chips = Wrap(*(Text(f" {t} ", style="$bg on $primary", wrap=False) for t in TAGS), gap=1, line_gap=1)
    table = Table(COLUMNS, s.rows, s.row, drag=s.drag, id="tasks")
    page = col(
        row(
            Panel(chips, title="Wrap", width=WRAP_WIDTH),
            Panel(Box(Padding(Text("padded (1, 2)"), (1, 2)), style="on $surface"), title="Padding"),
            Panel(Align(Text("right, bottom", style="$primary"), "right", "bottom"), title="Align", grow=1),
            gap=1,
        ),
        Panel(table, title="Table (drag the rows, or shift+↑/↓)", focused=ctx.focused and not s.drawer),
        row(Button("toggle drawer (d)", id="drawer"),
            Text(f"  picked: {DRAWER_ITEMS[s.place].lower()}", style="$muted")),
        gap=1,
    )
    return layers(page, drawer(s), ghost(s))


update = Update()


def toggle(s: State) -> State:
    opening = not s.drawer
    return s.set(drawer=opening, slide=s.slide.retarget(1.0 if opening else 0.0, s.frame))


def drawer_open(s: State) -> bool:
    return s.drawer


def drawer_closed(s: State) -> bool:
    return not s.drawer


@update.on(Click, target=("place", int), when=drawer_open)
def click_place(s: State, msg: Click) -> State:
    return toggle(s.set(place=msg.target[1]))


@update.on(Click, when=drawer_open)
def click_outside(s: State) -> State:
    """The open drawer is modal: a click anywhere else (the button too) closes it."""
    return toggle(s)


@update.key("up", "k", "down", "j", when=drawer_open)
def move_place(s: State, key: Key) -> State:
    return s.set(place=clamp(s.place + STEPS[key.name], 0, len(DRAWER_ITEMS) - 1))


@update.key("enter", "esc", help="close", when=drawer_open)
def close_drawer(s: State) -> State:
    return toggle(s)


@update.on(MOUSE)
def drag_rows(s: State, msg):
    if not s.drag.handles(msg):
        return None
    drag = s.drag.handle(msg)
    if isinstance(msg, Click) and s.drag.draggable(msg.target):  # pressing a row selects it
        return s.set(drag=drag, row=msg.target[1])
    if not drag.dropped:
        return s.set(drag=drag)
    (_, src), target = drag.dropped
    dst = target[1] if isinstance(target, tuple) else len(s.rows) - 1
    return s.set(drag=drag, rows=reorder(s.rows, src, dst), row=dst)


@update.key("up", "k", "down", "j", when=drawer_closed)
def move_row(s: State, key: Key) -> State:
    return s.set(row=clamp(s.row + STEPS[key.name], 0, len(s.rows) - 1))


@update.key("shift+up", "shift+down", help="move row", when=drawer_closed)
def shift_row(s: State, key: Key) -> State:
    dst = clamp(s.row + (1 if key.name == "shift+down" else -1), 0, len(s.rows) - 1)
    return s.set(rows=reorder(s.rows, s.row, dst), row=dst)


@update.on(Click, target="drawer")
def clicked(s: State) -> State:
    return toggle(s)


@update.key("d", help="drawer")
def pressed(s: State) -> State:
    return toggle(s)


@update.on(Tick)
def advance(s: State) -> State:
    return s.set(frame=s.frame + 1)


PAGE = Page("Layout extras", "Basics", "Wrap, Padding, Align, a sliding drawer and draggable table rows", view, '''
Wrap(*chips, gap=1)      Padding(child, (1, 2))      Align(child, "right", "bottom")
Overlay(menu, align="left", slide=tween.value(m.frame))     # 0 hidden .. 1 in place
Table(cols, m.rows, drag=m.drag, id="tasks")     m.set(rows=reorder(m.rows, src, dst))
''', State(), update)
