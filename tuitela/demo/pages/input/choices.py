"""Choices: RadioGroup, MultiSelect, Stepper and ClosableTabs."""

from __future__ import annotations

from .... import (
    Button,
    ClosableTabs,
    Model,
    MultiSelect,
    MultiSelectState,
    Panel,
    RadioGroup,
    Stepper,
    Text,
    Update,
    clamp,
    col,
    remove_at,
    row,
)
from ...page import Ctx, Page

SIZES = ("small", "medium", "large")
LANGS = ("Python", "Rust", "Go", "Lua", "Zig")
STEPS = ("Account", "Profile", "Review")
FILES = ("main.py", "README.md", "notes.txt", "data.json")


class State(Model):
    size: str = SIZES[0]
    langs: MultiSelectState = MultiSelectState(chosen=frozenset({0}))
    step: int = 0
    tabs: tuple[str, ...] = FILES
    tab: int = 0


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


def view(s: State, ctx: Ctx):
    chosen = ", ".join(LANGS[i] for i in sorted(s.langs.chosen)) or "none"
    tabs = (ClosableTabs(s.tabs, s.tab, on_change=set_tab, on_close=close) if s.tabs
            else Text("all closed (r reopens)", style="$muted"))
    left = col(
        Panel(RadioGroup(SIZES, s.size, on_change=set_size), Text(f"size: {s.size}", style="$muted"),
              title="RadioGroup"),
        Panel(MultiSelect(s.langs, LANGS), Text(chosen, style="$muted", wrap=False),
              title="MultiSelect (space, a, n)"),
        width=34,
    )
    right = col(
        Panel(Stepper(STEPS, s.step, on_change=go_step),
              row(Button("Back", on_click=back), Text(" "), Button("Next", on_click=advance)),
              title="Stepper (←/→ or click a step)"),
        Panel(tabs, title="ClosableTabs (←/→ · del closes · click ×)"),
        grow=1,
    )
    return row(left, right, gap=1)


update = Update()


@update.key("r", help="reopen tabs")
def reopen(s: State) -> State:
    return s.set(tabs=FILES, tab=0)


PAGE = Page("Choices", "Input", "RadioGroup, MultiSelect, Stepper and ClosableTabs", view, '''
RadioGroup(["small", "medium"], m.size, on_change=set_size)    # set_size(m, option)
MultiSelect(m.langs, LANGS)          # MultiSelectState: space, a, n, clicks
Stepper(STEPS, m.step, on_change=go_step)       Button("Next", on_click=advance)
ClosableTabs(m.tabs, m.tab, on_change=set_tab, on_close=close)   # close(m, index)
''', State(), update)
