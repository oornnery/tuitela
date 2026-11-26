import pytest

from tuitela import look
from tuitela.render import look as looks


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
