"""Terminal: your shell in a panel (POSIX). Every key goes to the shell; f6 goes back to the menu."""

from __future__ import annotations

from dataclasses import field

from .... import Model, Panel, Text, Update, col
from ....core.pty import SUPPORTED
from ....widgets.terminal import Terminal, TerminalExited, TerminalOutput, TerminalState
from ...page import Ctx, Page, Tick

ESCAPE = ("f6",)  # the gallery's own key to leave the page: the shell never sees it


class State(Model):
    term: TerminalState = field(default_factory=lambda: TerminalState(id=("demo-terminal", 0), escape=ESCAPE))
    started: bool = False
    runs: int = 0  # shells started so far: part of the terminal id

TERMINAL_HEIGHT = 18  # fixed, so the code sample below stays on screen


def fresh(s: State) -> State:
    """A new shell (the old one ended): a new id, so a late message from the old one is ignored."""
    old, runs = s.term, s.runs + 1
    term = TerminalState(id=("demo-terminal", runs), argv=old.argv, env=old.env, escape=ESCAPE)
    return s.set(term=term, started=False, runs=runs)


def hint(s: State, ctx: Ctx) -> Text:
    if not SUPPORTED:
        return Text("embedded terminals need a POSIX system (Linux or macOS)", style="$muted")
    if s.started and not s.term.running:
        status = s.term.error or (f"exit status {s.term.status}" if s.term.exited else "exited")
        return Text(f"the shell ended ({status}) · enter starts a new one", style="$warning")
    if not ctx.focused:
        return Text("enter (or a click) focuses the shell · f6 comes back to the menu", style="$muted")
    return Text("every key goes to the shell · f6 back to the menu · shift+pgup/pgdn or the wheel scroll back",
                style="$muted")


def view(s: State, ctx: Ctx):
    title = s.term.title or "shell"
    return col(
        Panel(Terminal(s.term, focused=ctx.focused), title=title, focused=ctx.focused, padding=0,
              height=TERMINAL_HEIGHT, id="terminal"),
        hint(s, ctx),
        gap=1,
    )


update = Update()


@update.on(Tick, when=lambda s: SUPPORTED and not s.started)
def start(s: State):
    """The page was opened: start the shell (spawning is a side effect, so it is a cmd)."""
    return s.set(started=True), s.term.start()


@update.key("enter", when=lambda s: s.started and not s.term.running)
def restart(s: State):
    return start(fresh(s))


@update.on((TerminalOutput, TerminalExited))
def from_shell(s: State, msg):
    return s.set(term=s.term.handle(msg)) if s.term.handles(msg) else s


update.bind("term")


CODE = '''
class M(Model):
    term: TerminalState = TerminalState(escape=("f6",))  # f6 never reaches the shell

update.bind("term")                                       # keys, paste, wheel, mouse
@update.on((TerminalOutput, TerminalExited))
def out(m, msg): return m.set(term=m.term.handle(msg))

return m, m.term.start()                                  # spawning is a cmd
Panel(Terminal(m.term, focused=True), title=m.term.title, grow=1)
'''

PAGE = Page("Terminal", "App", "your shell in a panel (pty, POSIX)", view, CODE, State(), update,
            typing=lambda s: s.term.running)
