"""A small terminal multiplexer: split panes and tabs of shells, in the spirit of tmux and zellij.

ctrl+b, then:  | split right   - split below   arrows / h j k l move   x close   z zoom
               c new tab       1-9 go to tab   d / q quit             ctrl+b sends ctrl+b
               s sync typing   : one command   m mark pane            a mark all / none
Click a pane to focus it. A pane whose shell exits closes itself; the last one ends the app.

Several shells at once: the group is the marked panes (m, a), or every pane of the tab when none is
marked. `s` turns sync on: what you type goes to the whole group. `:` asks for one command and runs it
in every shell of the group.
"""

from __future__ import annotations

from typing import Any, Union

from tela import (
    App,
    Cancelled,
    Click,
    Confirmed,
    Key,
    Model,
    Panel,
    Paste,
    Prompted,
    Scroll,
    Tabs,
    Text,
    Update,
    col,
    confirm,
    prompt,
    row,
)
from tela.layout.panes import SplitPane
from tela.widgets.terminal import Terminal, TerminalExited, TerminalOutput, TerminalState

PREFIX = "ctrl+b"
Layout = Union[int, tuple]  # a terminal id, or (vertical, first, second)
COMMANDS = "| - split · ←↑↓→ move · x close · z zoom · c tab · s sync · : command · m mark · a all · d quit"
MARK = "●"  # in the title of a marked pane
DIRECTIONS = {"left": (-1, 0), "h": (-1, 0), "right": (1, 0), "l": (1, 0),
              "up": (0, -1), "k": (0, -1), "down": (0, 1), "j": (0, 1)}


class Mux(Model):
    terms: tuple[TerminalState, ...] = ()
    tabs: tuple[Layout, ...] = ()  # one layout per tab
    focus: tuple[int, ...] = ()  # the focused terminal id of each tab
    tab: int = 0
    zoom: bool = False
    prefix: bool = False  # ctrl+b was pressed: the next key is a command
    sync: bool = False  # typing goes to the whole group, not only the focused pane
    marked: frozenset[int] = frozenset()  # panes picked for the group; empty: every pane of the tab
    next_id: int = 0

    def term(self, id: int) -> TerminalState:
        return next(t for t in self.terms if t.id == id)

    @property
    def focused(self) -> TerminalState:
        return self.term(self.focus[self.tab])

    @property
    def group(self) -> tuple[int, ...]:
        """The shells that receive a synced key or a broadcast command."""
        marked = tuple(t.id for t in self.terms if t.id in self.marked)
        return marked or (tuple(leaves(self.tabs[self.tab])) if self.tabs else ())

    def put(self, term: TerminalState) -> Mux:
        return self.set(terms=tuple(term if t.id == term.id else t for t in self.terms))

    def with_focus(self, id: int) -> Mux:
        return self.set(focus=self.focus[: self.tab] + (id,) + self.focus[self.tab + 1 :])

    def new_term(self) -> tuple[Mux, Any, int]:
        term = TerminalState(id=self.next_id, escape=(PREFIX,))
        return self.set(terms=(*self.terms, term), next_id=self.next_id + 1), term.start(), term.id


# ---------------------------------------------------------------- layout trees


def leaves(tree: Layout) -> list[int]:
    return [tree] if isinstance(tree, int) else leaves(tree[1]) + leaves(tree[2])


def split(tree: Layout, target: int, new: int, vertical: bool) -> Layout:
    if isinstance(tree, int):
        return (vertical, tree, new) if tree == target else tree
    return (tree[0], split(tree[1], target, new, vertical), split(tree[2], target, new, vertical))


def remove(tree: Layout, target: int) -> Layout | None:
    if isinstance(tree, int):
        return None if tree == target else tree
    first, second = remove(tree[1], target), remove(tree[2], target)
    if first is None or second is None:
        return first if second is None else second
    return (tree[0], first, second)


# ---------------------------------------------------------------- actions


def new_tab(m: Mux):
    m, cmd, id = m.new_term()
    m = m.set(tabs=(*m.tabs, id), focus=(*m.focus, id), tab=len(m.tabs), zoom=False)
    return m, cmd


def split_focused(m: Mux, vertical: bool):
    m, cmd, id = m.new_term()
    tabs = m.tabs[: m.tab] + (split(m.tabs[m.tab], m.focus[m.tab], id, vertical),) + m.tabs[m.tab + 1 :]
    return m.set(tabs=tabs, zoom=False).with_focus(id), cmd


def ask_quit(m: Mux):
    shells = f"{len(m.terms)} shell{'s' * (len(m.terms) != 1)}"
    return confirm(f"Quit the multiplexer? {shells} will be closed.", title="Quit", yes="Quit", danger=True,
                   tag="quit")


def last_closed(m: Mux):
    """The last shell ended (exit or ctrl+d): do not vanish; offer to quit or to open a fresh shell."""
    empty = m.set(terms=(), tabs=(), focus=(), tab=0, zoom=False, sync=False, marked=frozenset())
    return empty, confirm("The last shell ended. Quit the multiplexer?", title="Quit", yes="Quit", no="New shell",
                          tag="last")


def close_term(m: Mux, id: int):
    """Drop terminal `id` from its tab (and the tab when it empties); quit after the last one."""
    tabs, focus = [], []
    for tree, focused in zip(m.tabs, m.focus, strict=True):
        rest = remove(tree, id)
        if rest is not None:
            tabs.append(rest)
            focus.append(focused if focused in leaves(rest) else leaves(rest)[0])
    if not tabs:
        return last_closed(m)
    terms = tuple(t for t in m.terms if t.id != id)
    m = m.set(marked=m.marked - {id})
    return m.set(terms=terms, tabs=tuple(tabs), focus=tuple(focus), tab=min(m.tab, len(tabs) - 1), zoom=False)


def move_focus(m: Mux, dx: int, dy: int) -> Mux:
    """Focus the nearest pane in that direction (by where the panes were drawn last frame)."""
    here = m.focused.session.area
    if here is None:
        return m
    cx, cy = here.x + here.w / 2, here.y + here.h / 2
    best, best_distance = None, float("inf")
    for id in leaves(m.tabs[m.tab]):
        area = m.term(id).session.area
        if area is None or id == m.focus[m.tab]:
            continue
        ox, oy = area.x + area.w / 2 - cx, area.y + area.h / 2 - cy
        if ox * dx + oy * dy <= 0:  # not in that direction
            continue
        distance = abs(ox) + abs(oy) + 2 * abs(ox * dy + oy * dx)  # straight ahead wins over diagonal
        if distance < best_distance:
            best, best_distance = id, distance
    return m if best is None else m.with_focus(best)


def command(m: Mux, key: str):
    """The key after the prefix."""
    m = m.set(prefix=False)
    if not m.tabs:  # every shell is gone and the quit dialog was dismissed some other way
        return new_tab(m) if key == "c" else (m, ask_quit(m)) if key in ("d", "q") else m
    if key in ("|", "%"):
        return split_focused(m, vertical=False)
    if key in ("-", '"'):
        return split_focused(m, vertical=True)
    if key in DIRECTIONS:
        return move_focus(m, *DIRECTIONS[key])
    if key == "x":
        m.focused.hangup()  # its TerminalExited closes the pane
        return close_term(m, m.focus[m.tab])
    if key == "z":
        return m.set(zoom=not m.zoom)
    if key == "c":
        return new_tab(m)
    if key.isdigit() and 1 <= int(key) <= len(m.tabs):
        return m.set(tab=int(key) - 1, zoom=False)
    if key == "s":
        return m.set(sync=not m.sync)
    if key == "m":
        return m.set(marked=m.marked ^ {m.focus[m.tab]})
    if key == "a":
        everyone = frozenset(t.id for t in m.terms)
        return m.set(marked=frozenset() if m.marked == everyone else everyone)
    if key == ":":
        return m, prompt(f"Command for {len(m.group)} shells", title="Run everywhere", placeholder="e.g. git status",
                         tag="broadcast")
    if key in ("d", "q"):
        return m, ask_quit(m)
    if key == PREFIX:
        m.focused.send(b"\x02")
    return m


# ---------------------------------------------------------------- update


update = Update()


@update.on(Key, when=lambda m: m.prefix)
def after_prefix(m: Mux, key: Key):
    return command(m, key.name)


@update.key(PREFIX, when=lambda m: not m.prefix)
def arm(m: Mux) -> Mux:
    return m.set(prefix=True)


@update.on((TerminalOutput, TerminalExited))
def from_child(m: Mux, msg):
    if not any(t.id == msg.id for t in m.terms):
        return m  # a pane closed with x: its exit arrives later
    if isinstance(msg, TerminalExited):
        return close_term(m, msg.id)
    return m.put(m.term(msg.id).handle(msg))


@update.on(Click, target=("pane", int))
def click(m: Mux, msg: Click):
    id = msg.target[1]
    if id != m.focus[m.tab]:
        return m.with_focus(id)
    term = m.term(id)
    return m.put(term.handle(msg)) if term.handles(msg) else m


@update.on(Scroll, target=("pane", int))
def wheel(m: Mux, msg: Scroll):
    term = m.term(msg.target[1])
    return m.put(term.handle(msg)) if term.handles(msg) else m


@update.on(Confirmed, tag=lambda t: t in ("quit", "last"))
def quit_confirmed(m: Mux):
    raise App.Quit(m)


@update.on(Cancelled, tag="last")
def fresh_shell(m: Mux):
    return new_tab(m)


@update.on(Prompted, tag="broadcast")
def broadcast(m: Mux, msg: Prompted) -> Mux:
    """Run one command in every shell of the group: the text, then enter."""
    if msg.value.strip():
        for id in m.group:
            m.term(id).send(msg.value.encode() + b"\r")
    return m


@update.on((Key, Paste))
def typed(m: Mux, msg):
    """Keys go to the focused shell, or to the whole group while sync is on."""
    if not m.tabs:
        return m
    for id in (m.group if m.sync else (m.focus[m.tab],)):
        term = m.term(id)
        if term.handles(msg):
            m = m.put(term.handle(msg))
    return m


# ---------------------------------------------------------------- view


def pane(m: Mux, id: int, **layout):
    term, focused = m.term(id), id == m.focus[m.tab]
    title = f"{MARK} " * (id in m.marked) + (term.title or f"shell {id}")
    synced = m.sync and id in m.group  # this shell gets what you type: its border says so
    return Panel(Terminal(term, focused=focused or synced), title=title, focused=focused, padding=0,
                 border_style="$warning" if synced else None, id=("pane", id), **layout)


def panes(m: Mux, tree: Layout, **layout):
    if isinstance(tree, int):
        return pane(m, tree, **layout)
    return SplitPane(panes(m, tree[1]), panes(m, tree[2]), vertical=tree[0], **layout)


def status(m: Mux):
    if m.prefix:
        mode, hint = Text(" PREFIX ", style="bold $bg on $warning"), COMMANDS
    else:
        mode, hint = Text(" ctrl+b ", style="$bg on $primary"), "prefix"
    zoom = Text(" ZOOM ", style="bold $warning") if m.zoom else Text("")
    group = f"{len(m.group)} shells" if m.tabs else ""
    sync = Text(f" SYNC {group} ", style="bold $bg on $warning") if m.sync else Text("")
    marks = Text(f" {MARK} {len(m.marked)} marked ", style="$warning") if m.marked and not m.sync else Text("")
    return row(mode, Text(" " + hint, style="$muted", wrap=False, grow=1), marks, sync, zoom)


def view(m: Mux):
    if not m.tabs:
        return col(Text("no shells", style="$muted", grow=1), status(m))
    body = pane(m, m.focus[m.tab], grow=1) if m.zoom else panes(m, m.tabs[m.tab], grow=1)
    labels = [f"{i + 1}:{m.term(f).title or 'shell'}"[:20] for i, f in enumerate(m.focus)]
    return col(Tabs(labels, m.tab), body, status(m))


if __name__ == "__main__":
    first, start = new_tab(Mux())
    App(first, update, view, init=start, quit_on_ctrl_c=False, suspend=False).run()
