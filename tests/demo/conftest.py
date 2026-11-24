"""A demo page run on its own: its state is the App's model, so the tests do not depend on the gallery shell."""

from collections.abc import Callable

import pytest

from tuitela import App
from tuitela.demo.page import Ctx, Page
from tuitela.testing import Tester

SIZE = (120, 40)


class PageView:
    """The page's view as an App view (the page has the focus, no search)."""

    def __init__(self, page: Page) -> None:
        self.page = page

    def __call__(self, state):
        return self.page.view(state, Ctx())


def run_page(page: Page, size: tuple[int, int] = SIZE, *, cmds: bool = False) -> Tester:
    return Tester(App(page.state, page.update, PageView(page), quit_key=None), size, cmds=cmds)


@pytest.fixture
def open_page() -> Callable[..., Tester]:
    return run_page
