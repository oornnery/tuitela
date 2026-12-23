"""The Layouts page: every arrangement at both widths, one pane at a time on the narrow one."""

import pytest

from tuitela.demo.pages.app import layouts

ALWAYS_WHOLE = {"Dashboard", "Chat", "Steps", "Reading"}  # these have no tabs on a narrow screen


@pytest.mark.parametrize("name", layouts.LAYOUTS)
def test_every_layout_draws_wide_and_narrow(open_page, name):
    t = open_page(layouts.PAGE)
    t.press(*["right"] * list(layouts.LAYOUTS).index(name))
    use = layouts.LAYOUTS[name][1]
    assert use in t.screen()
    wide = t.screen()
    t.press("n")
    assert t.model.narrow and use in t.screen() and t.screen() != wide
    rows_of_tabs = sum("▁▁▁▁" in line for line in t.screen().splitlines())
    assert rows_of_tabs == (1 if name in ALWAYS_WHOLE else 2)


def test_a_narrow_board_shows_one_column_at_a_time(open_page):
    t = open_page(layouts.PAGE)
    t.press(*["right"] * 5)
    assert all(word in t.screen() for word in ("write the docs", "fix the parser", "first release"))
    t.press("n")
    assert "write the docs" in t.screen() and "fix the parser" not in t.screen()
    t.click(text=" doing ")
    assert "fix the parser" in t.screen() and "write the docs" not in t.screen()


def test_the_dividers_of_the_workbench_move_with_the_keyboard(open_page):
    t = open_page(layouts.PAGE)
    t.press("right", "right")
    while t.focus != ("editor",):
        t.press("tab")
    column = t.screen().splitlines()[4].index("app.py")
    t.press("ctrl+left")
    assert t.screen().splitlines()[4].index("app.py") < column
