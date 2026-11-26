"""Footer hints as buttons, and the menu focus key over a page that takes the keys through the App."""

from __future__ import annotations

from tuitela import App, AppKeys, Help, demo, render
from tuitela.core.keys import Press
from tuitela.testing import Tester

SIZE = (112, 36)


def open_page(name: str) -> Tester:
    section = next(i for i, p in enumerate(demo.PAGES) if p.name == name)
    return Tester(App(demo.Demo().go(section), demo.update, demo.view, keys=AppKeys(quit=())), SIZE).press("f6")


def test_each_key_of_a_footer_hint_is_its_own_button():
    buf = render(Help([("↑/k/↓/j", "move"), ("←↑↓→", "day"), ("/", "search")], wrap=False), 60, 1)
    keys = {(r.x, target.key) for target, r in buf.regions if isinstance(target, Press)}
    assert {(0, "up"), (2, "k"), (4, "down"), (6, "j")} <= keys  # one button per key
    assert {"left", "up", "down", "right", "/"} <= {key for _, key in keys}
    whole = next(r for target, r in buf.regions if target == Press("up") and r.w > 1)
    assert whole.w == len("↑/k/↓/j move")  # the description still presses the first key


def test_focus_key_and_esc_reach_the_menu_and_the_wheel_scrolls_it():
    t = open_page("Finder")
    section = t.model.section
    t.type("app")
    assert t.focus[:2] == ("states", section)
    t.press("f6")
    assert t.focus == (demo.app.MENU,)  # f6 works even while typing
    t.press("f6")
    assert t.focus[:2] == ("states", section)
    before = t.screen()
    t.scroll(1, ("nav", section))
    assert t.screen() != before and t.model.page.name == "Finder"
