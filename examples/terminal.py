"""Your shell inside a tuitela panel: the title comes from the shell (OSC), ctrl+\\ quits, the wheel and
shift+pgup/pgdn scroll back. Quits when the shell exits."""

from tuitela import App, Footer, Header, Model, Panel, Update, col, quit
from tuitela.widgets.terminal import (
    DEFAULT_ESCAPE,
    Terminal,
    TerminalExited,
    TerminalOutput,
    TerminalState,
)


class Shell(Model):
    term: TerminalState


update = Update()
update.key(*DEFAULT_ESCAPE)(quit)
update.bind("term")


@update.on(TerminalOutput)
def output(m: Shell, msg: TerminalOutput) -> Shell:
    return m.set(term=m.term.handle(msg))


@update.on(TerminalExited)
def exited(m: Shell, msg: TerminalExited) -> Shell:
    raise App.Quit(m.set(term=m.term.handle(msg)))


def view(m: Shell):
    keys = [("ctrl+\\", "quit"), ("shift+pgup/pgdn", "scroll back"), ("wheel", "scroll")]
    return col(
        Header("tuitela terminal", m.term.title or "shell"),
        Panel(Terminal(m.term, focused=True), title=m.term.title or "shell", focused=True, padding=0, grow=1),
        Footer(keys),
    )


if __name__ == "__main__":
    model = Shell(term=TerminalState())
    # ctrl+c and ctrl+z belong to the shell, not to the app
    final = App(model, update, view, init=model.term.start(), quit_on_ctrl_c=False, suspend=False).run()
    if final.term.exited:
        print(f"shell exited with status {final.term.status}")
