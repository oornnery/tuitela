import pytest

from tela.render.style import set_color_mode


@pytest.fixture(autouse=True)
def truecolor():
    """The tests compare truecolor codes; the terminal of whoever runs them must not change that."""
    set_color_mode("truecolor")
    yield
    set_color_mode("truecolor")
