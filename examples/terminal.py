"""Your shell inside a tuitela panel: the title comes from the shell (OSC), ctrl+\\ quits (twice: it asks first),
f12 switches the theme, the wheel and shift+pgup/pgdn scroll back. Quits when the shell exits."""

from tuitela import App, AppKeys, Footer, Header, Model, Panel
from tuitela.widgets.terminal import DEFAULT_ESCAPE, Terminal, TerminalState

THEME_KEY = "f12"  # every other key belongs to the shell; programs in it rarely use f12


class Shell(Model):
    term: TerminalState


def quit_question(_m: Shell) -> str:
    return "Quit? The shell will be closed."


def exited(m: Shell):
    raise App.Quit(m)


def view(m: Shell):
    yield Header("tuitela terminal", m.term.title or "shell")
    with Panel(title=m.term.title or "shell", padding=0, grow=1):
        yield Terminal(m.term, on_exit=exited)
    yield Footer()


if __name__ == "__main__":
    model = Shell(term=TerminalState())
    # every key belongs to the shell (ctrl+c and ctrl+z too): ctrl+\ quits, the theme key is f12
    final = App(model, view, init=model.term.start(), suspend=False, keys=AppKeys(quit=DEFAULT_ESCAPE, theme=THEME_KEY),
                confirm_quit=quit_question).run()
    if final.term.exited:
        print(f"shell exited with status {final.term.status}")
