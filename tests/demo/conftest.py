"""A demo page run on its own: its state is the App's model, so the tests do not depend on the gallery shell."""

from collections.abc import Callable

import pytest

from tuitela import App, AppKeys
from tuitela.demo.page import Page
from tuitela.testing import Tester

SIZE = (120, 40)


def run_page(page: Page, size: tuple[int, int] = SIZE, *, cmds: bool = False) -> Tester:
    return Tester(App(page.state, page.update, page.view, keys=AppKeys(quit=())), size, cmds=cmds)


@pytest.fixture
def open_page() -> Callable[..., Tester]:
    return run_page
