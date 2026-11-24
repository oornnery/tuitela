"""Choices: RadioGroup, MultiSelect, Stepper, KeyValueEditor and ClosableTabs."""

from __future__ import annotations

from .... import (
    Button,
    Click,
    ClosableTabs,
    Focus,
    KeyValueEditor,
    KeyValueState,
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
PARTS = ("radio", "multi", "steps", "kv", "tabs")


class State(Model):
    focus: Focus = Focus(PARTS)
    size: int = 0
    langs: MultiSelectState = MultiSelectState(count=len(LANGS), chosen=frozenset({0}))
    step: int = 0
    kv: KeyValueState = KeyValueState(id="pairs")
    tabs: tuple[str, ...] = FILES
    tab: int = 0


def on(s: State, ctx: Ctx, part: str) -> bool:
    return ctx.focused and s.focus.is_on(part)


def view(s: State, ctx: Ctx):
    chosen = ", ".join(LANGS[i] for i in sorted(s.langs.chosen)) or "none"
    tabs = (ClosableTabs(s.tabs, s.tab, id="tab") if s.tabs
            else Text("all closed (r reopens)", style="$muted"))
    left = col(
        Panel(RadioGroup(SIZES, s.size, focused=on(s, ctx, "radio"), id="size"), title="RadioGroup",
              focused=on(s, ctx, "radio"), id="radio"),
        Panel(MultiSelect(LANGS, s.langs, focused=on(s, ctx, "multi"), id="lang"),
              Text(chosen, style="$muted", wrap=False), title="MultiSelect (space, a, n)",
              focused=on(s, ctx, "multi"), id="multi"),
        width=34,
    )
    right = col(
        Panel(Stepper(STEPS, s.step), row(Button("Back", id="back"), Text(" "), Button("Next", id="next")),
              title="Stepper (←/→)", focused=on(s, ctx, "steps"), id="steps"),
        Panel(KeyValueEditor(s.kv, focused=on(s, ctx, "kv")), title="KeyValueEditor (enter adds · ctrl+d deletes)",
              focused=on(s, ctx, "kv"), id="kv"),
        Panel(tabs, title="ClosableTabs (←/→ · x closes)", focused=on(s, ctx, "tabs"), id="tabs"),
        grow=1,
    )
    return row(left, right, gap=1)


update = Update()


@update.key("tab", "shift+tab", when=lambda s: s.focus.is_on("kv"))
def kv_cells(s: State, key):
    """tab walks the editor cells; past the last (or the first) it moves on to the next panel."""
    moved = s.kv.handle(key)
    return s.set(kv=moved) if moved != s.kv else None


update.focus("focus", help="next panel")
update.bind("langs", when=lambda s: s.focus.is_on("multi"))
update.bind("kv", when=lambda s: s.focus.is_on("kv"))


@update.key("up", "down", help="choose", when=lambda s: s.focus.is_on("radio"))
def radio_keys(s: State, key) -> State:
    return s.set(size=clamp(s.size + (1 if key.name == "down" else -1), 0, len(SIZES) - 1))


@update.key("right", when=lambda s: s.focus.is_on("steps"), help="next")
def advance(s: State) -> State:
    return s.set(step=min(s.step + 1, len(STEPS)))


@update.key("left", when=lambda s: s.focus.is_on("steps"), help="back")
def back(s: State) -> State:
    return s.set(step=max(s.step - 1, 0))


@update.key("left", "right", when=lambda s: s.focus.is_on("tabs") and bool(s.tabs))
def switch_tab(s: State, key) -> State:
    return s.set(tab=(s.tab + (1 if key.name == "right" else -1)) % len(s.tabs))


@update.key("x", when=lambda s: s.focus.is_on("tabs") and bool(s.tabs), help="close tab")
def close_key(s: State) -> State:
    return close(s, s.tab)


@update.key("r", when=lambda s: s.focus.is_on("tabs"), help="reopen tabs")
def reopen(s: State) -> State:
    return s.set(tabs=FILES, tab=0)


def close(s: State, index: int) -> State:
    tabs = remove_at(s.tabs, index)
    return s.set(tabs=tabs, tab=clamp(s.tab if s.tab < index else s.tab - 1, 0, max(0, len(tabs) - 1)))


@update.on(Click, target=("size", int))
def click_radio(s: State, msg: Click) -> State:
    return s.set(size=msg.target[1], focus=s.focus.to("radio"))


@update.on(Click, target=("lang", int))
def click_lang(s: State, msg: Click) -> State:
    langs = s.langs.set(cursor=msg.target[1]).toggle(msg.target[1])
    return s.set(langs=langs, focus=s.focus.to("multi"))


@update.on(Click, target=("pairs", int, int))
def click_cell(s: State, msg: Click) -> State:
    return s.set(kv=s.kv.handle(msg), focus=s.focus.to("kv"))


@update.on(Click, target=("tab", int))
def click_tab(s: State, msg: Click) -> State:
    return s.set(tab=msg.target[1], focus=s.focus.to("tabs"))


@update.on(Click, target=("tab", "close", int))
def click_close(s: State, msg: Click) -> State:
    return close(s, msg.target[2]).set(focus=s.focus.to("tabs"))


@update.on(Click, target="next")
def click_advance(s: State) -> State:
    return advance(s).set(focus=s.focus.to("steps"))


@update.on(Click, target="back")
def click_back(s: State) -> State:
    return back(s).set(focus=s.focus.to("steps"))


PAGE = Page("Choices", "Input", "RadioGroup, MultiSelect, Stepper, KeyValueEditor and ClosableTabs", view, '''
RadioGroup(["small", "medium"], m.size)       MultiSelect(LANGS, m.langs)
Stepper(["Account", "Profile", "Review"], m.step)   KeyValueEditor(m.headers)
ClosableTabs(m.tabs, m.tab, id="tab")    # Click: ("tab", i) and ("tab", "close", i)
''', State(), update, typing=lambda s: s.focus.is_on("kv"))
