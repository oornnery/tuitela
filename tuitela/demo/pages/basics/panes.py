"""Panes: menu bar with submenus, draggable SplitPane, Tooltip and context menu."""

from __future__ import annotations

from .... import (
    Button,
    Cancelled,
    Click,
    Key,
    ListView,
    Menu,
    MenuState,
    Model,
    MouseMove,
    Panel,
    Picked,
    SplitPane,
    SplitState,
    Text,
    Tooltip,
    Update,
    col,
    menu,
    row,
)
from ...page import Ctx, Page

FRUITS = ("apple", "banana", "grape", "pear", "mango", "kiwi")
ACTIONS = (("Open", "enter"), ("Rename", "f2"), ("Export", ["PNG", "SVG"]), None, ("Copy", "ctrl+c"),
           ("Delete", "del"))
BAR = (("File", ["New", ("Save", "ctrl+s"), ("Export", ["PNG", "SVG", "PDF"]), None, "Close"]),
       ("Edit", [("Copy", "ctrl+c"), ("Paste", "ctrl+v")]),
       ("Help", ["Shortcuts", "About"]))
MENU_AT = (40, 14)  # where the menu opens from the keyboard before the mouse crosses the screen
TIP = "opens the context menu (m or click)"


class State(Model):
    bar: MenuState = MenuState(items=BAR, horizontal=True, id="bar")
    split: SplitState = SplitState(ratio=0.4, id="split")
    hover: bool = False
    pointer: tuple[int, int] = MENU_AT
    picked: str = "—"


def view(s: State, ctx: Ctx):
    left = Panel(ListView(FRUITS, 0, focused=False), title="fruits", grow=1)
    right = Panel(Text("drag the │ bar with the mouse", style="$muted"),
                  Text("or use ctrl+← and ctrl+→", style="$muted"), Text(""),
                  Text(f"ratio: {s.split.ratio:.0%}", style="bold"), title="detail", grow=1)
    button = Tooltip(Button("Actions", variant="primary", focused=s.hover, id="context"), TIP, show=s.hover)
    return col(
        Menu(s.bar, focused=False, style="on $surface"),
        SplitPane(left, right, ratio=s.split.ratio, dragging=s.split.dragging, id="split", height=8),
        row(button, Text(f"  picked from the menu: {s.picked}", style="$muted")),
        Text("b or click: menu bar (arrows, enter, esc) · m or the button: context menu", style="$muted"),
        gap=1,
    )


update = Update()


@update.on((Key, Click), when=lambda s: s.bar.sub is not None)
def bar_picked(s: State, ev):
    """Before the bind: enter or a click on an item without a submenu is the pick."""
    item = s.bar.picked(ev)
    return s.set(bar=s.bar.close(), picked=item.label) if item else None


update.bind("bar", when=lambda s: s.bar.sub is not None)  # arrows, enter, esc, click and mouse hover


def bar_closed(s: State) -> bool:
    return s.bar.sub is None


@update.key("b", help="menu bar", when=bar_closed)
def open_bar(s: State) -> State:
    return s.set(bar=s.bar.open())


@update.on(Click, target=("bar", int))
def click_bar(s: State, msg: Click) -> State:
    return s.set(bar=s.bar.handle(msg))


update.bind("split")  # ctrl+←/→, click on the divider, drag and release


@update.key("m", help="menu", when=bar_closed)
def open_by_key(s: State):
    return s, menu(ACTIONS, tag="actions", at=s.pointer)


@update.on(Click, target="context")
def open_by_click(s: State, msg: Click):
    return s, menu(ACTIONS, tag="actions", at=(msg.x, msg.y + 1))


@update.on(Picked, tag="actions")
def picked(s: State, msg: Picked) -> State:
    return s.set(picked=msg.value)


@update.on(Cancelled, tag="actions")
def cancelled(s: State) -> State:
    return s.set(picked="(cancelled)")


@update.on(MouseMove)
def hover(s: State, msg: MouseMove) -> State:
    return s.set(hover=msg.target == "context", pointer=(msg.x, msg.y))


PAGE = Page("Panes", "Basics", "menu bar, SplitPane, Tooltip and context menu", view, '''
bar = MenuState(items=[("File", [("Export", ["PNG"])])], horizontal=True, id="bar")
Menu(m.bar)         item = m.bar.picked(ev)      # update.bind("bar") does the rest
SplitPane(a, b, ratio=m.split.ratio, dragging=m.split.dragging, id="split")
Tooltip(Button("Actions", id="actions"), "opens the menu", show=m.hover)
return m, menu(["Open", ("Copy", "ctrl+c"), None, "Delete"], at=(x, y))
''', State(), update)
