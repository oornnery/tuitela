"""Drag and drop: kanban with Drag and List(drag=...), reorderable tabs and files dropped on the terminal."""

from __future__ import annotations

from collections.abc import Hashable

from .... import (
    Box,
    Click,
    Col,
    Drag,
    Layers,
    List,
    ListState,
    Model,
    MouseMove,
    Panel,
    Paste,
    Release,
    Row,
    Tabs,
    Text,
    Update,
    clamp,
    drag_ghost,
    dropped_paths,
    move_between,
    reorder,
)
from ...page import Page

LISTS = ("todo", "done")
MAX_FILES = 4  # dropped files shown (the latest)
LIST_ROWS = 5
MOUSE = (Click, MouseMove, Release)


class State(Model):
    todo: ListState = ListState(("wash the dishes", "water the plants", "read a book", "buy fruit"))
    done: ListState = ListState(("set the table",))
    cards: Drag = Drag(accepts=LISTS)
    tabs: tuple[str, ...] = ("monday", "tuesday", "wednesday", "thursday", "friday")
    tab: int = 0
    tab_drag: Drag = Drag(accepts=("days",))
    files: tuple[str, ...] = ()

    def lists(self) -> dict[Hashable, tuple]:
        return {name: getattr(self, name).items for name in LISTS}

    def with_lists(self, lists: dict) -> State:
        """The lists changed: a drag still under way would point at a card that moved, so it ends here."""
        changed = {name: getattr(self, name).with_items(items) for name, items in lists.items()}
        return self.set(cards=Drag(accepts=LISTS), **changed)


def other(name: str) -> str:
    return LISTS[1 - LISTS.index(name)]


def move_card(s: State, name: str) -> State:
    """enter on a card (`on_select`, with the list name as `value`) moves it to the other list."""
    return s.with_lists(move_between(s.lists(), (name, getattr(s, name).index), other(name)))


def column(s: State, name: str) -> Panel:
    cards = getattr(s, name)
    body = List(cards, on_select=move_card, value=name, drag=s.cards, id=name, empty="drop here")
    return Panel(Box(body, id=name, height=LIST_ROWS), title=f"{name} ({len(cards)})", grow=1)


def ghost(s: State):
    if s.cards.active:
        name, i = s.cards.source
        return drag_ghost(s.cards, getattr(s, name).items[i])
    if s.tab_drag.active:
        return drag_ghost(s.tab_drag, s.tabs[s.tab_drag.source[1]])
    return None


def switch_tab(s: State, tab: int) -> State:
    return s.set(tab=tab)


def board(s: State):
    files = "\n".join(s.files[-MAX_FILES:]) or "drag files from the file manager onto the terminal"
    with Col(gap=1):
        yield Tabs(s.tabs, s.tab, on_change=switch_tab, drag=s.tab_drag, id="days")
        with Row(gap=1):
            yield column(s, "todo")
            yield column(s, "done")
        with Panel(title=f"dropped files ({len(s.files)})"):
            yield Text(files, style="$muted" if not s.files else None)


def view(s: State):
    with Layers():
        yield board(s)
        yield ghost(s)


update = Update()


@update.on(MOUSE)
def drag_cards(s: State, msg):
    if not s.cards.handles(msg):
        return None  # not a card: falls through to the tabs
    drag = s.cards.handle(msg)
    if isinstance(msg, Click) and s.cards.draggable(msg.target):  # pressing a card marks it
        name, i = msg.target
        return s.set(cards=drag, **{name: getattr(s, name).to(i)})
    return s.set(cards=drag).with_lists(move_between(s.lists(), *drag.dropped)) if drag.dropped else s.set(cards=drag)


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


@update.key("shift+left", "shift+right", help="move day")
def move_tab(s: State, key) -> State:
    dst = clamp(s.tab + (1 if key.name == "shift+right" else -1), 0, len(s.tabs) - 1)
    return s.set(tabs=reorder(s.tabs, s.tab, dst), tab=dst)


@update.on(Paste)
def dropped(s: State, msg: Paste):
    paths = dropped_paths(msg.text)
    return s.set(files=s.files + tuple(p.name for p in paths)) if paths else None


PAGE = Page("Drag and drop", "App", "kanban, reorderable tabs and files dropped on the terminal", view, '''
drag = Drag(accepts=("todo", "done"))     List(m.todo, drag=m.drag, id="todo")
d = m.drag.handle(msg); m.set(drag=d, **move_between(lists, *d.dropped))
Layers(screen, drag_ghost(m.drag, "moving"))     dropped_paths(paste.text)
''', State(), update)
