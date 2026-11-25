import pytest

from tuitela.render.style import default_border, default_solid, set_border, set_color_mode, set_solid


@pytest.fixture(autouse=True)
def truecolor():
    """The tests compare truecolor codes; the terminal of whoever runs them must not change that."""
    set_color_mode("truecolor")
    border, solid = default_border(), default_solid()
    yield
    set_color_mode("truecolor")
    set_border(border)  # a test (or a demo page under test) may switch the library's default border
    set_solid(solid)  # or the default look (the Looks page has a key for it)
