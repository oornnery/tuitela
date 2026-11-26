"""Panes: menu bar with submenus, draggable SplitPane, Tooltip, a Clickable with a tip and context menu."""

from __future__ import annotations

from .... import (
    Button,
    Clickable,
    Col,
    List,
    Menu,
    MenuState,
    Model,
    MouseMove,
    Panel,
    Row,
    SplitPane,
    SplitPaneState,
    Text,
    Tooltip,
    Update,
    fx,
)
from ...page import Page

FRUITS = ("apple", "banana", "grape", "pear", "mango", "kiwi")
ACTIONS = (("Open", "enter"), ("Rename", "f2"), ("Export", ["PNG", "SVG"]), None, ("Copy", "ctrl+c"),
           ("Delete", "del"))
BAR = (("File", ["New", ("Save", "ctrl+s"), ("Export", ["PNG", "SVG", "PDF"]), None, "Close"]),
       ("Edit", [("Copy", "ctrl+c"), ("Paste", "ctrl+v")]),
       ("Help", ["Shortcuts", "About"]))
MENU_AT = (40, 14)  # where the menu opens from the keyboard before the mouse crosses the screen
TIP = "opens the context menu (m or click)"


class State(Model):
    bar: MenuState = MenuState(items=BAR, horizontal=True)
    split: SplitPaneState = SplitPaneState(ratio=0.4)
    pointer: tuple[int, int] = MENU_AT
    picked: str = "—"

    @property
    def bar_closed(self) -> bool:
        return self.bar.sub is None


def picked(s: State, label: str) -> State:
    return s.set(picked=label)


def cancelled(s: State) -> State:
    return s.set(picked="(cancelled)")


def cleared(s: State) -> State:
    return s.set(picked="—")


update = Update()


@update.key("b", help="menu bar", when="bar_closed")
def open_bar(s: State):
    return s.set(bar=s.bar.expand()), fx.focus("bar")


@update.key("m", help="menu", when="bar_closed")
def open_menu(s: State):
    return s, fx.menu(ACTIONS, on_pick=picked, on_cancel=cancelled, at=s.pointer)


@update.on(MouseMove)
def pointer(s: State, msg: MouseMove) -> State:
    """The context menu opens where the mouse is."""
    return s.set(pointer=(msg.x, msg.y + 1))


def view(s: State):
    left = Panel(List(FRUITS), title="fruits", grow=1)
    right = Panel(Text("drag the │ bar with the mouse", style="$muted"),
                  Text("or use ctrl+← and ctrl+→ with the focus inside", style="$muted"), Text(""),
                  Text(f"ratio: {s.split.ratio:.0%}", style="bold"), title="detail", grow=1)
    with Col(gap=1):
        yield Menu(s.bar, on_pick=picked, style="on $surface")
        yield SplitPane(left, right, s.split, height=8)
        with Row():
            yield Tooltip(Button("Actions", variant="primary", on_click=open_menu), TIP)
            yield Text(f"  picked from the menu: {s.picked} ", style="$muted")
            yield Clickable(Text("✕", style="$muted"), on_click=cleared, tip="click to clear the pick", key="clear")
        yield Text("b or click: menu bar (arrows, enter, esc) · m or the button: context menu", style="$muted")


PAGE = Page("Panes", "Basics", "menu bar, SplitPane, Tooltip, Clickable and context menu", view, '''
bar: MenuState = MenuState(items=[("File", [("Export", ["PNG"])])], horizontal=True)
Menu(m.bar, on_pick=run)          # run(m, label)
SplitPane(a, b, m.split)          # drag the divider, or ctrl+←/→
Tooltip(Button("Actions", on_click=actions), "opens the menu")   # on hover
Clickable(Text("✕"), on_click=cleared, tip="clear")   # never takes the focus
return m, fx.menu(["Open", ("Copy", "ctrl+c"), None, "Quit"], on_pick=run, at=(x, y))
''', State(), update)
