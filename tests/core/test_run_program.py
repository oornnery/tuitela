"""`run(argv)`: the terminal goes to a program until it ends, then the App draws again and reports its code."""

import asyncio
import sys

import pytest

from tuitela import App, AppKeys, Col, Footer, Model, Text, Update
from tuitela.core.effects import run
from tuitela.core.terminal import NOT_FOUND, HeadlessTerminal, _Base
from tuitela.testing import Tester


class Doc(Model):
    code: int | None = -1


def edited(m: Doc, code: int | None) -> Doc:
    return m.set(code=code)


def doc_update() -> Update:
    update = Update()

    @update.key("e", help="edit")
    def edit(m: Doc):
        return m, run(["vi", "notes.txt"], on_done=edited)

    return update


def doc_view(m: Doc):
    return Col(Text(f"code {m.code}"), Footer())


class Runs(HeadlessTerminal):
    """A terminal where the program 'runs' and ends with code 3."""

    def run_program(self, argv):
        self.programs.append(argv)
        return 3


class Fake(_Base):
    """The real terminal's sequence of steps, with the writes kept and no termios."""

    def __init__(self):
        super().__init__()
        self.steps: list[str] = []

    def write(self, s: str) -> None:
        self.steps.append("write")

    def _restore(self) -> None:
        self.steps.append("restore")

    def _take_back(self) -> None:
        self.steps.append("take back")


def test_the_app_gives_the_terminal_and_draws_whole_again_with_the_code():
    app = App(Doc(), doc_update(), doc_view)
    term = Runs((30, 4))

    async def script(pilot):
        await pilot.press("e")
        await pilot.pause()

    asyncio.run(app._main(script, term))
    assert app.model.code == 3 and term.programs == [("vi", "notes.txt")]
    after = "".join(term.output).split("\x1b[2J", 1)
    assert len(after) == 2 and "code 3" in after[1]  # cleared and drawn whole after the program


def test_headless_and_in_the_tester_nothing_runs_and_the_code_is_none():
    assert Tester(App(Doc(), doc_update(), doc_view)).press("e").model.code is None

    async def script(pilot):
        await pilot.press("e")

    assert App(Doc(), doc_update(), doc_view).run(autopilot=script, headless=True).code is None


def test_a_real_terminal_restores_runs_and_takes_back():
    term = Fake()
    assert term.run_program((sys.executable, "-c", "raise SystemExit(4)")) == 4
    assert term.steps == ["write", "restore", "take back"]
    assert Fake().run_program(("/no/such/program",)) == NOT_FOUND


def test_argv_must_be_a_list():
    with pytest.raises(ValueError, match="argv"):
        run("vi notes.txt")


def test_the_footer_shows_the_theme_key():
    screen = Tester(App(Doc(), doc_update(), doc_view), (60, 3)).screen()
    assert "theme" in screen and "edit" in screen
    assert "theme" not in Tester(App(Doc(), doc_update(), doc_view, keys=AppKeys(theme=None)), (60, 3)).screen()
