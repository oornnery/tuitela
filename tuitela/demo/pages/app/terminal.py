"""Terminal: your shell in a panel. Every key goes to the shell; f6 goes back to the menu."""

from __future__ import annotations

from dataclasses import field

from .... import Col, Model, Panel, Text, Update
from ....core.pty import SUPPORTED
from ....widgets.terminal import Terminal, TerminalState
from ...page import Page

ESCAPE = ("f6",)  # the gallery's own key to leave the page: the shell never sees it
FIRST_START = 0.1  # seconds after the page opens before the shell starts
TERMINAL_HEIGHT = 18  # fixed, so the code sample below stays on screen


def new_terminal() -> TerminalState:
    return TerminalState(id=("demo-terminal", 0), escape=ESCAPE)


class State(Model):
    term: TerminalState = field(default_factory=new_terminal)
    started: bool = False
    runs: int = 0  # shells started so far: part of the terminal id
    title: str = "shell"

    @property
    def waiting(self) -> bool:
        return SUPPORTED and not self.started

    @property
    def ended(self) -> bool:
        return self.started and not self.term.running


def fresh(s: State) -> State:
    """A new shell (the old one ended): a new id, so a late message from the old one is ignored."""
    old, runs = s.term, s.runs + 1
    term = TerminalState(id=("demo-terminal", runs), argv=old.argv, env=old.env, escape=ESCAPE)
    return s.set(term=term, started=False, runs=runs, title="shell")


def renamed(s: State, title: str) -> State:
    return s.set(title=title or "shell")


update = Update()


@update.every(FIRST_START, when="waiting")
def start(s: State):
    """The page was opened: start the shell (spawning is a side effect, so it is a cmd)."""
    return s.set(started=True), s.term.start()


@update.key("enter", help="new shell", when="ended")
def restart(s: State):
    return start(fresh(s))


def hint(s: State) -> Text:
    if not SUPPORTED:
        return Text("embedded terminals need Linux, macOS or Windows 10 1809 or newer", style="$muted")
    if s.ended:
        status = s.term.error or (f"exit status {s.term.status}" if s.term.exited else "exited")
        return Text(f"the shell ended ({status}) · enter starts a new one", style="$warning")
    return Text("with the focus every key goes to the shell · f6 back to the menu · shift+pgup/pgdn or the wheel "
                "scroll back", style="$muted")


def view(s: State):
    with Col(gap=1):
        with Panel(title=s.title, padding=0, height=TERMINAL_HEIGHT):
            yield Terminal(s.term, on_title=renamed)
        yield hint(s)


CODE = '''
class M(Model):
    term: TerminalState = TerminalState(escape=("f6",))  # f6 never reaches the shell

return m, m.term.start()                                  # spawning is a cmd
Panel(Terminal(m.term, on_exit=ended, on_title=renamed), grow=1)
def ended(m, status): ...                   # status None: it could not start
'''

PAGE = Page("Terminal", "App", "your shell in a panel (a pseudo-terminal)", view, CODE, State(), update)
