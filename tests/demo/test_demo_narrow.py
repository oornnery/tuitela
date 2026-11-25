"""The gallery on an 80x24 terminal: readable menu names, and the page keeps the rows its code box would take."""

from tuitela import App
from tuitela.demo.app import Demo, update, view
from tuitela.demo.pages import PAGES
from tuitela.testing import Tester


def gallery(size: tuple[int, int], page: str = "Text") -> Tester:
    return Tester(App(Demo(section=[p.name for p in PAGES].index(page)), update, view), size)


def test_menu_names_stay_whole_on_a_narrow_terminal():
    screen = gallery((80, 24), "Pickers").screen()
    assert "Layout extras" in screen or "Autocomplete" in screen
    assert "Pickers" in screen and "Pick…" not in screen


def test_code_box_only_on_a_tall_terminal():
    assert "─ code ─" in gallery((140, 42)).screen()
    assert "─ code ─" not in gallery((80, 24)).screen()


def test_buttons_wrap_instead_of_being_squeezed():
    screen = gallery((80, 24), "Pickers").screen()
    assert "  Date (d)      Color (c)" in screen  # whole labels, on a second line
