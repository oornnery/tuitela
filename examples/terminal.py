"""Your shell inside a tuitela panel: the title comes from the shell (OSC), ctrl+\\ quits, the wheel and
shift+pgup/pgdn scroll back. Quits when the shell exits."""

from tuitela import App, Footer, Header, Model, Panel, Update, col, quit
from tuitela.widgets.terminal import DEFAULT_ESCAPE, Terminal, TerminalState


class Shell(Model):
    term: TerminalState


update = Update()
update.key(*DEFAULT_ESCAPE, help="quit")(quit)


def exited(m: Shell):
    raise App.Quit(m)


def view(m: Shell):
    return col(
        Header("tuitela terminal", m.term.title or "shell"),
        Panel(Terminal(m.term, on_exit=exited), title=m.term.title or "shell", padding=0, grow=1),
        Footer(),
    )


if __name__ == "__main__":
    model = Shell(term=TerminalState())
    # every key belongs to the shell (ctrl+c and ctrl+z too): no default quit or theme key
    final = App(model, update, view, init=model.term.start(), quit_on_ctrl_c=False, suspend=False, quit_key=None,
                theme_key=None).run()
    if final.term.exited:
        print(f"shell exited with status {final.term.status}")
