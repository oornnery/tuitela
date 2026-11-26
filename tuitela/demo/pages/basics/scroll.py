"""Scrolling: a Viewport that scrolls by itself, one whose position lives in the model, one anchored at the bottom
with no scrollbar and one scrolled sideways; a vertical SplitPane and a Tooltip shown by a value, not by the
pointer."""

from __future__ import annotations

from .... import Col, List, Model, Panel, Row, Slider, SplitPane, SplitPaneState, Switch, Text, Tooltip, Viewport
from ...page import Page

LINES = 30
WORDS = ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet", "kilo")
VIEW_ROWS = 8  # rows of each Viewport panel, borders included
SPLIT_ROWS = 7
SLIDER_WIDTH = 28
MAX_X = 40  # columns the wide text can be scrolled to the right
TIP = "shown while show=True"
TOP = ("one", "two", "three", "four")


class State(Model):
    offset: float = 0  # rows scrolled: a Slider works on a float
    x: float = 0
    split: SplitPaneState = SplitPaneState(0.5, vertical=True)
    tip: bool = True


def set_offset(s: State, offset: float) -> State:
    return s.set(offset=offset)


def set_x(s: State, x: float) -> State:
    return s.set(x=x)


def set_tip(s: State, on: bool) -> State:
    return s.set(tip=on)


def lines() -> Text:
    return Text("\n".join(f"line {n:02}" for n in range(1, LINES + 1)))


def wide() -> Text:
    return Text("\n".join(f"{n:02} " + " ".join(WORDS) for n in range(1, LINES + 1)), wrap=False)


def viewports(s: State):
    offset = int(s.offset)
    # four at once on purpose: they scroll in different ways, and one slider moves two of them side by side
    with Row(gap=1, height=VIEW_ROWS):
        with Panel(title="by itself", subtitle="wheel, pgup/pgdn", grow=1):
            yield Viewport(lines(), focusable=True, key="free")
        with Panel(title="m.offset", subtitle="from the model", grow=1):
            yield Viewport(lines(), offset)
        with Panel(title='anchor="bottom"', subtitle="scrollbar=False", grow=1):
            yield Viewport(lines(), offset, anchor="bottom", scrollbar=False)
        with Panel(title="x=m.x", subtitle="sideways", grow=1):
            yield Viewport(wide(), x=int(s.x))


def view(s: State):
    with Col(gap=1):
        yield from viewports(s)
        with Row(gap=2):
            yield Text("offset", style="$muted")
            yield Slider(s.offset, maximum=LINES - 1, on_change=set_offset, width=SLIDER_WIDTH, key="offset")
            yield Text("x", style="$muted")
            yield Slider(s.x, maximum=MAX_X, on_change=set_x, width=SLIDER_WIDTH, key="x")
        with Row(gap=1, height=SPLIT_ROWS):
            with Panel(title="SplitPane(top, bottom, vertical=True)", subtitle="ctrl+↑/↓", padding=0, grow=1):
                yield SplitPane(List(TOP, key="top"), Text(f" ratio {s.split.ratio:.0%}", style="$muted"), s.split,
                                grow=1)
            with Panel(title="Tooltip(child, text, show=m.tip)", grow=1):
                yield Switch(s.tip, "show", on_change=set_tip, key="tip")
                yield Text("")
                yield Row(Tooltip(Text("no pointer needed", style="$primary"), TIP, show=s.tip))


PAGE = Page("Scrolling", "Basics", "Viewport by itself, from the model, anchored and sideways; vertical SplitPane",
            view, '''
Viewport(child)                    # scrolls by itself: the wheel, pgup/pgdn, home/end
Viewport(child, m.offset)          # the position lives in the model
Viewport(child, m.offset, anchor="bottom", scrollbar=False)   # 0 shows the end: a log
Viewport(table, x=m.x)             # sideways: the child keeps its own width
SplitPane(top, bottom, m.split, vertical=True)  # SplitPaneState(0.5, vertical=True)
Tooltip(child, "saved", show=m.saved)              # shown by a value, not the pointer
''', State())
