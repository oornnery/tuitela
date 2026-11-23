import pytest

from tela.render.style import set_color_mode


@pytest.fixture(autouse=True)
def truecolor():
    """Os testes comparam códigos truecolor; o terminal de quem roda não pode mudar isso."""
    set_color_mode("truecolor")
    yield
    set_color_mode("truecolor")
