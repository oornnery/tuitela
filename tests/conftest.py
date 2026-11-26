import pytest

from tuitela import look
from tuitela.render import look as looks

PIXEL_TERMINALS = ("KITTY_WINDOW_ID", "TERM_PROGRAM", "WT_SESSION")  # what `Image(protocol="auto")` looks for


@pytest.fixture(autouse=True)
def truecolor():
    """The tests compare truecolor codes; the terminal of whoever runs them must not change that. A test (or a demo
    page under test) may also switch the theme, the default border, the solid look or a widget's default look: they
    come back after it."""
    look.set(colors="truecolor")
    theme, border, solid, widgets = look.theme, look.border, look.solid, looks.defaults()
    yield
    look.set(theme=theme, border=border, solid=solid, colors="truecolor")
    looks.set_defaults(**{name: getattr(widgets, name) for name in looks.CHOICES})


@pytest.fixture(autouse=True)
def text_terminal(monkeypatch):
    """Images draw in half blocks, whatever terminal runs the tests (kitty, iTerm2, Windows Terminal, foot...)."""
    for name in PIXEL_TERMINALS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
