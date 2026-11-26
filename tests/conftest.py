import pytest

from tuitela import look


@pytest.fixture(autouse=True)
def truecolor():
    """The tests compare truecolor codes; the terminal of whoever runs them must not change that. A test (or a demo
    page under test) may also switch the theme, the default border or the solid look: they come back after it."""
    look.set(colors="truecolor")
    theme, border, solid = look.theme, look.border, look.solid
    yield
    look.set(theme=theme, border=border, solid=solid, colors="truecolor")
