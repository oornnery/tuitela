"""Drag and drop: kanban with Drag and ListView(drag=...), reorderable tabs and files dropped on the terminal."""

from __future__ import annotations

from .... import (
    Box,
    Click,
    Drag,
    ListView,
    Model,
    MouseMove,
    Panel,
    Paste,
    Release,
    Tabs,
    Text,
    Update,
    clamp,
    col,
    drag_ghost,
    dropped_paths,
    layers,
    move_between,
    reorder,
    row,
)
from ...page import Ctx, Page

LISTS = ("todo", "done")
MAX_FILES = 4  # dropped files shown (the latest)
LIST_ROWS = 5
MOUSE = (Click, MouseMove, Release)


class State(Model):
    todo: tuple[str, ...] = ("wash the dishes", "water the plants", "read a book", "buy fruit")
    done: tuple[str, ...] = ("set the table",)
    cards: Drag = Drag(accepts=LISTS)
    tabs: tuple[str, ...] = ("monday", "tuesday", "wednesday", "thursday", "friday")
    tab: int = 0
    tab_drag: Drag = Drag(accepts=("days",))
    files: tuple[str, ...] = ()
    card: tuple[str, int] = ("todo", 0)  # the card marked from the keyboard: (list, index)

    @property
    def marked(self) -> tuple[str, int]:
        """The marked card, kept inside its list (a drop can make the list shorter)."""
        name, i = self.card
        return name, min(i, len(getattr(self, name)) - 1)


def column(s: State, name: str, focused: bool) -> Panel:
    items = getattr(s, name)
    marked = s.marked[1] if s.marked[0] == name else -1
    body = (ListView(items, marked, focused=focused, drag=s.cards, id=name) if items
            else Text("drop here", style="$muted"))
    return Panel(Box(body, id=name, height=LIST_ROWS), title=f"{name} ({len(items)})", grow=1,
                 focused=focused and s.card[0] == name)


def ghost(s: State):
    for drag, labels in ((s.cards, None), (s.tab_drag, s.tabs)):
        if drag.active:
            name, i = drag.source
            return drag_ghost(drag, (labels or getattr(s, name))[i])
    return None


def view(s: State, ctx: Ctx):
    files = "\n".join(s.files[-MAX_FILES:]) or "drag files from the file manager onto the terminal"
    page = col(
        Tabs(s.tabs, s.tab, drag=s.tab_drag, id="days"),
        row(column(s, "todo", ctx.focused), column(s, "done", ctx.focused), gap=1),
        Panel(Text(files, style="$muted" if not s.files else None), title=f"dropped files ({len(s.files)})"),
        gap=1,
    )
    return layers(page, ghost(s))


update = Update()


@update.on(MOUSE)
def drag_cards(s: State, msg):
    if not s.cards.handles(msg):
        return None  # not a card: falls through to the tabs
    drag = s.cards.handle(msg)
    if isinstance(msg, Click) and s.cards.draggable(msg.target):  # pressing a card marks it
        return s.set(cards=drag, card=msg.target)
    lists = move_between({n: getattr(s, n) for n in LISTS}, *drag.dropped) if drag.dropped else {}
    return s.set(cards=drag, **lists)


def other(name: str) -> str:
    return LISTS[1 - LISTS.index(name)]


@update.key("up", "k", "down", "j")
def mark_card(s: State, key) -> State:
    name, i = s.marked
    step = -1 if key.name in ("up", "k") else 1
    return s.set(card=(name, clamp(i + step, 0, max(0, len(getattr(s, name)) - 1))))


@update.key("tab", "shift+tab", help="other list")
def other_list(s: State) -> State:
    name = other(s.card[0])
    return s.set(card=(name, clamp(s.card[1], 0, max(0, len(getattr(s, name)) - 1))))


@update.key("enter", " ", help="move card")
def move_card(s: State) -> State:
    name, i = s.marked
    if i < 0:
        return s
    moved = s.set(**move_between({n: getattr(s, n) for n in LISTS}, (name, i), other(name)))
    return moved.set(card=(name, clamp(i, 0, max(0, len(getattr(moved, name)) - 1))))


@update.on(MOUSE)
def drag_tabs(s: State, msg):
    if not s.tab_drag.handles(msg):
        return None
    drag = s.tab_drag.handle(msg)
    if isinstance(msg, Click) and s.tab_drag.draggable(msg.target):  # a click picks the tab; a drag reorders
        return s.set(tab_drag=drag, tab=msg.target[1])
    if not drag.dropped:
        return s.set(tab_drag=drag)
    (_, src), target = drag.dropped
    dst = target[1] if isinstance(target, tuple) else len(s.tabs) - 1
    return s.set(tab_drag=drag, tabs=reorder(s.tabs, src, dst), tab=dst)


@update.key("left", "right", help="switch day")
def switch_tab(s: State, key) -> State:
    return s.set(tab=(s.tab + (1 if key.name == "right" else -1)) % len(s.tabs))


@update.key("shift+left", "shift+right", help="move day")
def move_tab(s: State, key) -> State:
    dst = clamp(s.tab + (1 if key.name == "shift+right" else -1), 0, len(s.tabs) - 1)
    return s.set(tabs=reorder(s.tabs, s.tab, dst), tab=dst)


@update.on(Paste)
def dropped(s: State, msg: Paste):
    paths = dropped_paths(msg.text)
    return s.set(files=s.files + tuple(p.name for p in paths)) if paths else None


PAGE = Page("Drag and drop", "App", "kanban, reorderable tabs and files dropped on the terminal", view, '''
drag = Drag(accepts=("todo", "done"))     ListView(m.todo, drag=m.drag, id="todo")
d = m.drag.handle(msg); m.set(drag=d, **move_between(lists, *d.dropped))
layers(screen, drag_ghost(m.drag, "moving"))     dropped_paths(paste.text)
''', State(), update)
