"""A small terminal multiplexer: split panes and tabs of shells, in the spirit of tmux and zellij.

ctrl+b, then:  | split right   - split below   arrows / h j k l move   x close   z zoom
               c new tab       n / p next, previous tab   1-9 go to tab
               s sync: what you type goes to every pane of this tab   t theme
               ? every key     d / q quit                 ctrl+b sends ctrl+b
Click a pane to focus it, a tab to switch to it. A pane whose shell exits closes itself; the last one asks
whether to quit. Quitting with shells running asks first.

Sync belongs to the tab where it was turned on: other tabs, and tabs opened later, are not affected.
"""

from __future__ import annotations

from functools import partial
from typing import Any, Union

from tuitela import App, AppKeys, Click, Help, Key, Model, Panel, Paste, Row, Tabs, Text, Update, fx
from tuitela.layout.panes import SplitPane
from tuitela.widgets.terminal import Terminal, TerminalState

PREFIX = "ctrl+b"
Layout = Union[int, tuple]  # a terminal id, or (vertical, first, second)
# after the prefix: the status line shows the ones that fit, `?` all of them with their longer names
COMMANDS = (("?", "every key"), ("d", "quit"), ("|", "split right"), ("-", "split below"), ("x", "close"),
            ("c", "new tab"), ("z", "zoom"), ("s", "sync"))
EVERY_KEY = (("|  %", "split to the right"), ('-  "', "split below"), ("arrows  h j k l", "move to a pane"),
             ("x", "close the pane"), ("z", "zoom the pane, and back"), ("c", "new tab"),
             ("n  p", "next tab, previous tab"), ("1-9", "go to that tab"),
             ("s", "sync: type in every pane of the tab"), ("t", "theme"), (PREFIX, f"send {PREFIX} to the shell"),
             ("d  q", "quit"))
DIRECTIONS = {"left": (-1, 0), "h": (-1, 0), "right": (1, 0), "l": (1, 0),
              "up": (0, -1), "k": (0, -1), "down": (0, 1), "j": (0, 1)}


class Mux(Model):
    terms: tuple[TerminalState, ...] = ()
    tabs: tuple[Layout, ...] = ()  # one layout per tab
    focus: tuple[int, ...] = ()  # the focused terminal id of each tab
    tab: int = 0
    zoom: bool = False
    prefix: bool = False  # ctrl+b was pressed: the next key is a command
    synced: tuple[bool, ...] = ()  # per tab: typing goes to every pane of that tab
    next_id: int = 0

    def term(self, id: int) -> TerminalState:
        return next(t for t in self.terms if t.id == id)

    @property
    def focused(self) -> TerminalState:
        return self.term(self.focus[self.tab])

    @property
    def sync(self) -> bool:
        return bool(self.tabs) and self.synced[self.tab]

    @property
    def group(self) -> tuple[int, ...]:
        """The shells that receive what you type: every pane of the tab with sync on, else the focused one."""
        if not self.tabs:
            return ()
        return tuple(leaves(self.tabs[self.tab])) if self.sync else (self.focus[self.tab],)

    def put(self, term: TerminalState) -> Mux:
        return self.set(terms=tuple(term if t.id == term.id else t for t in self.terms))

    def with_focus(self, id: int) -> Mux:
        return self.set(focus=self.focus[: self.tab] + (id,) + self.focus[self.tab + 1 :])

    def new_term(self) -> tuple[Mux, Any, int]:
        term = TerminalState(id=self.next_id, escape=(PREFIX,))
        return self.set(terms=(*self.terms, term), next_id=self.next_id + 1), term.start(), self.next_id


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
    m = m.set(tabs=(*m.tabs, id), focus=(*m.focus, id), synced=(*m.synced, False), tab=len(m.tabs), zoom=False)
    return m, cmd


def split_focused(m: Mux, vertical: bool):
    m, cmd, id = m.new_term()
    tabs = m.tabs[: m.tab] + (split(m.tabs[m.tab], m.focus[m.tab], id, vertical),) + m.tabs[m.tab + 1 :]
    return m.set(tabs=tabs, zoom=False).with_focus(id), cmd


def quit_question(m: Mux) -> str | None:
    """`confirm_quit`: prefix d / q ask first while shells run."""
    if not m.terms:
        return None
    return f"Quit the multiplexer? {len(m.terms)} shell{'s' * (len(m.terms) != 1)} will be closed."


def last_closed(m: Mux):
    """The last shell ended (exit or ctrl+d): do not vanish; offer to quit or to open a fresh shell."""
    empty = m.set(terms=(), tabs=(), focus=(), synced=(), tab=0, zoom=False)
    return empty, fx.confirm("The last shell ended. Quit the multiplexer?", title="Quit", yes="Quit", no="New shell",
                          on_yes=quit_confirmed, on_no=fresh_shell)


def quit_confirmed(m: Mux):
    raise App.Quit(m)


def fresh_shell(m: Mux):
    return settled(new_tab(m))


def close_term(m: Mux, id: int):
    """Drop terminal `id` from its tab (and the tab when it empties); quit after the last one."""
    tabs, focus, synced = [], [], []
    for tree, focused, sync in zip(m.tabs, m.focus, m.synced, strict=True):
        rest = remove(tree, id)
        if rest is not None:
            tabs.append(rest)
            focus.append(focused if focused in leaves(rest) else leaves(rest)[0])
            synced.append(sync)
    if not tabs:
        return last_closed(m)
    terms = tuple(t for t in m.terms if t.id != id)
    m = m.set(synced=tuple(synced))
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


def close_focused(m: Mux):
    m.focused.hangup()  # its exit closes the pane
    return close_term(m, m.focus[m.tab])


def toggle_zoom(m: Mux) -> Mux:
    return m.set(zoom=not m.zoom)


def toggle_sync(m: Mux) -> Mux:
    return m.set(synced=m.synced[: m.tab] + (not m.sync,) + m.synced[m.tab + 1 :])


def ask_quit(m: Mux):
    return m, fx.quit  # the prefix is off; the App asks `quit_question` first


def open_themes(m: Mux):
    return m, fx.pick_theme()


def show_keys(m: Mux):
    return m, fx.alert(Help(EVERY_KEY, rows=True), title=f"After {PREFIX}")


def step_tab(m: Mux, by: int) -> Mux:
    return m.set(tab=(m.tab + by) % len(m.tabs), zoom=False)


# the keys after the prefix that need nothing but the model
AFTER_PREFIX = {
    "|": partial(split_focused, vertical=False), "%": partial(split_focused, vertical=False),
    "-": partial(split_focused, vertical=True), '"': partial(split_focused, vertical=True),
    "x": close_focused, "z": toggle_zoom, "c": new_tab, "s": toggle_sync, "d": ask_quit, "q": ask_quit,
    "t": open_themes, "?": show_keys, "n": partial(step_tab, by=1), "p": partial(step_tab, by=-1),
}


def command(m: Mux, key: str):
    """The key after the prefix."""
    m = m.set(prefix=False)
    if not m.tabs:  # every shell is gone and the quit dialog was dismissed some other way
        return new_tab(m) if key == "c" else (m, fx.quit) if key in ("d", "q") else m
    if key in AFTER_PREFIX:
        return AFTER_PREFIX[key](m)
    if key in DIRECTIONS:
        return move_focus(m, *DIRECTIONS[key])
    if key.isdigit() and 1 <= int(key) <= len(m.tabs):
        return m.set(tab=int(key) - 1, zoom=False)
    if key == PREFIX:
        m.focused.send(b"\x02")
    return m


def aim(m: Mux):
    """The App's focus follows the model: the focused shell gets the keys; nobody while ctrl+b waits for its
    command or while sync is on (the keys then go to `typed`, which sends them to every pane of the tab)."""
    if m.prefix or m.sync or not m.tabs:
        return fx.focus(None)
    return fx.focus(f"terms.{next(i for i, t in enumerate(m.terms) if t.id == m.focus[m.tab])}")


def settled(result):
    """An action's result and the focus for the new model, set first: a dialog then gives it back when it closes."""
    m, cmd = result if isinstance(result, tuple) else (result, None)
    return m, [c for c in (aim(m), cmd) if c is not None]


def exited(m: Mux, id: int):
    """A shell ended: its pane closes itself."""
    return settled(close_term(m, id)) if any(t.id == id for t in m.terms) else m


# ---------------------------------------------------------------- update


update = Update()


@update.on(Key, when="prefix")
def after_prefix(m: Mux, key: Key):
    return settled(command(m, key.name))


@update.key(PREFIX, unless="prefix")
def arm(m: Mux):
    return m.set(prefix=True), fx.focus(None)


@update.on(Click, target=("pane", int))
def click(m: Mux, msg: Click):
    return settled(m.with_focus(msg.target[1]))


def go_tab(m: Mux, index: int):
    return settled(m.set(tab=index, zoom=False))


@update.on((Key, Paste), when="sync")
def typed(m: Mux, msg):
    """With sync on, keys go to every pane of the tab."""
    for id in m.group:
        term = m.term(id)
        if term.handles(msg):
            m = m.put(term.handle(msg))
    return m


# ---------------------------------------------------------------- view


def pane(m: Mux, id: int, **layout):
    term = m.term(id)
    title = term.title or f"shell {id}"
    synced = m.sync and id in m.group  # this shell gets what you type: its border says so
    return Panel(Terminal(term, on_exit=exited, value=id), title=title, padding=0,
                 border_style="$warning" if synced else None, id=("pane", id), **layout)


def panes(m: Mux, tree: Layout, **layout):
    if isinstance(tree, int):
        return pane(m, tree, **layout)
    return SplitPane(panes(m, tree[1]), panes(m, tree[2]), vertical=tree[0], **layout)


def status(m: Mux):
    with Row():
        if m.prefix:
            yield Text(" PREFIX ", style="bold $bg on $warning")
            yield Text(" ")
            yield Help(COMMANDS, wrap=False, grow=1)
        else:
            yield Text(" ctrl+b ", style="$bg on $primary")
            yield Text(" then ? every key · | - split · c new tab · d quit", style="$muted", wrap=False, grow=1)
        if m.sync:
            yield Text(f" SYNC {len(m.group)} panes ", style="bold $bg on $warning")
        if m.zoom:
            yield Text(" ZOOM ", style="bold $warning")


def view(m: Mux):
    if not m.tabs:
        yield Text("no shells", style="$muted", grow=1)
        yield status(m)
        return
    labels = [f"{i + 1}:{m.term(f).title or 'shell'}"[:20] + " ⇄" * m.synced[i] for i, f in enumerate(m.focus)]
    yield Tabs(labels, m.tab, on_change=go_tab, focusable=False)  # clicks switch tabs; the keys stay with the shells
    yield pane(m, m.focus[m.tab], grow=1) if m.zoom else panes(m, m.tabs[m.tab], grow=1)
    yield status(m)


if __name__ == "__main__":
    first, start = new_tab(Mux())
    # every key belongs to the shells: no quit or theme key (ctrl+b then d quits)
    App(first, update, view, init=start, suspend=False, keys=AppKeys(quit=(), theme=None),
        confirm_quit=quit_question).run()
