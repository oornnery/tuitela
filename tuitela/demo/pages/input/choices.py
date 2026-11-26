"""Choices: RadioGroup, a List with checkboxes, Stepper and closable Tabs; s switches the RadioGroup, the Stepper
and the Tabs between the plain look and solid=True."""

from __future__ import annotations

from .... import (
    Button,
    Col,
    List,
    ListState,
    Model,
    Panel,
    RadioGroup,
    Row,
    Stepper,
    Tabs,
    Text,
    Update,
    clamp,
    remove_at,
)
from ...page import Page

SIZES = ("small", "medium", "large")
LANGS = ("Python", "Rust", "Go", "Lua", "Zig")
STEPS = ("Account", "Profile", "Review")
FILES = ("main.py", "README.md", "notes.txt", "data.json")


class State(Model):
    size: str = SIZES[0]
    langs: ListState = ListState(LANGS, chosen=frozenset({0}))
    step: int = 0
    tabs: tuple[str, ...] = FILES
    tab: int = 0
    solid: bool = False


def set_size(s: State, size: str) -> State:
    return s.set(size=size)


def go_step(s: State, step: int) -> State:
    return s.set(step=step)


def advance(s: State) -> State:
    return s.set(step=min(s.step + 1, len(STEPS)))


def back(s: State) -> State:
    return s.set(step=max(s.step - 1, 0))


def set_tab(s: State, index: int) -> State:
    return s.set(tab=index)


def close(s: State, index: int) -> State:
    tabs = remove_at(s.tabs, index)
    return s.set(tabs=tabs, tab=clamp(s.tab if s.tab < index else s.tab - 1, 0, max(0, len(tabs) - 1)))


def view(s: State):
    chosen = ", ".join(s.langs.chosen_items) or "none"
    with Row(gap=1):
        with Col(width="40%"):
            with Panel(title=f"RadioGroup(solid={s.solid})  (s: next)"):
                yield RadioGroup(SIZES, s.size, on_change=set_size, solid=s.solid)
                yield Text(f"size: {s.size}", style="$muted")
            with Panel(title="multi List (space, a, n)"):
                yield List(s.langs, multi=True)
                yield Text(chosen, style="$muted", wrap=False)
        with Col(grow=1):
            with Panel(title=f"Stepper(solid={s.solid})  (←/→ or click a step)"):
                yield Stepper(STEPS, s.step, on_change=go_step, solid=s.solid)
                yield Row(Button("Back", on_click=back), Text(" "), Button("Next", on_click=advance))
            with Panel(title=f"Tabs: on_close, solid={s.solid} (←/→ · del closes · click ×)"):
                if s.tabs:
                    yield Tabs(s.tabs, s.tab, on_change=set_tab, on_close=close, solid=s.solid)
                else:
                    yield Text("all closed (r reopens)", style="$muted")


update = Update()


@update.key("r", help="reopen tabs")
def reopen(s: State) -> State:
    return s.set(tabs=FILES, tab=0)


@update.key("s", help="solid")
def toggle_solid(s: State) -> State:
    return s.set(solid=not s.solid)


PAGE = Page("Choices", "Input", "RadioGroup, a List with checkboxes, Stepper and closable Tabs", view, '''
RadioGroup(["small", "medium"], m.size, on_change=set_size)    # set_size(m, option)
RadioGroup(SIZES, m.size, on_change=set_size, solid=True)      # marks as blocks
List(m.langs, multi=True)            # ListState(LANGS).chosen: space, a, n, clicks
Stepper(STEPS, m.step, on_change=go_step)       Button("Next", on_click=advance)
Tabs(m.tabs, m.tab, on_change=set_tab, on_close=close, solid=True)   # × closes
''', State(), update)
