"""The terminal example's frame, with a shell that is never started."""

import pytest
import terminal

from tuitela import App, AppKeys
from tuitela.testing import Tester
from tuitela.widgets.terminal import DEFAULT_ESCAPE, TerminalState


@pytest.mark.parametrize("size", [(60, 20), (80, 24), (120, 40)])
def test_the_footer_lists_the_keys_that_are_not_the_shells(size):
    keys = AppKeys(quit=DEFAULT_ESCAPE, theme=terminal.THEME_KEY)
    t = Tester(App(terminal.Shell(term=TerminalState()), terminal.view, suspend=False, keys=keys,
                   confirm_quit=terminal.quit_question), size)
    last = t.screen().rstrip().splitlines()[-1]
    assert "f12 theme" in last and last.endswith("ctrl+\\ quit") and "? help" not in last
    t.press("ctrl+\\")
    assert t.running and "Quit? The shell will be closed." in t.screen()
