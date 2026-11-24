import pytest

from tuitela.render.style import default_border, set_border, set_color_mode


@pytest.fixture(autouse=True)
def truecolor():
    """The tests compare truecolor codes; the terminal of whoever runs them must not change that."""
    set_color_mode("truecolor")
    border = default_border()
    yield
    set_color_mode("truecolor")
    set_border(border)  # a test (or a demo page under test) may switch the library's default border
