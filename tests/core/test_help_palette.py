"""The App's help panel (`AppKeys.help`, "?") and command palette (`AppKeys.palette`, ctrl+p): every active
shortcut, the focused widget's keys and the App's own keys, taken only when nothing in the app takes the key."""

from pathlib import Path

from tuitela import App, AppKeys, Field, Footer, Input, Key, List, ListState, Model, Text, Update
from tuitela.core.keys import Press
from tuitela.testing import Tester, assert_snapshot

SNAPSHOTS = Path(__file__).parent.parent / "snapshots"


class Notes(Model):
    count: int = 0
    items: ListState = ListState(("a", "b"))
    name: Field = Field()
    typing: bool = False


update = Update()


@update.key("+", help="add one")
def add(m: Notes) -> Notes:
    return m.set(count=m.count + 1)


@update.key("r", help="reset")
def reset(m: Notes) -> Notes:
    return m.set(count=0)


def view(m: Notes):
    yield Text(f"count {m.count}")
    yield Input(m.name, grow=1) if m.typing else List(m.items, grow=1)
    yield Footer()


def app_tester(keys: AppKeys = AppKeys(), model: Notes = Notes()) -> Tester:  # noqa: B008
    return Tester(App(model, update, view, keys=keys), (80, 16))


def test_the_footer_shows_the_help_key():
    assert "? help" in app_tester().screen().splitlines()[-1]


def test_help_toggles_a_panel_with_the_keys_grouped():
    t = app_tester().press("?")
    screen = t.screen()
    assert "─ Keys ─" in screen and "add one" in screen and "reset" in screen
    assert "List" in screen and "select" in screen  # the focused widget's keys, under its name
    assert "theme" in screen and "commands" in screen and "quit" in screen  # the App's own keys
    assert "─ Keys ─" not in t.press("?").screen()


def test_the_help_panel_looks_like_this():
    t = app_tester().press("?")
    assert_snapshot(t.app, 80, 16, SNAPSHOTS / "help_panel.txt")


def test_the_keys_still_work_while_the_panel_is_open():
    t = app_tester().press("?", "+")
    assert t.model.count == 1 and "add one" in t.screen()


def test_a_click_on_a_row_of_the_panel_presses_its_key():
    t = app_tester().press("?")
    t.click(Press("r"))
    t.press("+").click(Press("r"))
    assert t.model.count == 0


def test_a_focused_field_types_the_help_key():
    t = app_tester(model=Notes(typing=True)).press("tab", "?")
    assert t.model.name.value == "?" and "─ Keys ─" not in t.screen()


def test_a_shortcut_of_the_app_wins_over_the_help_key():
    own = Update()
    own.key("?")(add)  # hidden from the footer: it must not show "? help" either
    t = Tester(App(Notes(), own, view), (80, 16)).press("?")
    assert t.model.count == 1 and "─ Keys ─" not in t.screen() and "? help" not in t.screen()


def test_none_turns_the_help_key_off():
    t = app_tester(AppKeys(help=None)).press("?")
    assert "─ Keys ─" not in t.screen() and "? help" not in t.screen()


def plain_update(m: Notes, msg):
    if isinstance(msg, Key) and msg.name in ("?", "ctrl+p"):
        return m.set(count=m.count + 1)
    return m


def test_a_plain_update_function_keeps_the_help_and_palette_keys():
    t = Tester(App(Notes(), plain_update, view), (80, 16)).press("?", "ctrl+p")
    assert t.model.count == 2 and t.dialog is None


# ---------------------------------------------------------------- palette


def test_the_palette_runs_a_shortcut_as_if_pressed():
    t = app_tester().press("+", "+", "ctrl+p")
    assert t.dialog is not None and "reset" in t.screen()
    t.type("reset").press("enter")
    assert t.dialog is None and t.model.count == 0


def test_the_palette_lists_the_keys_beside_the_commands():
    screen = app_tester().press("ctrl+p").screen()
    assert "add one" in screen and "+" in screen and "ctrl+t" in screen


def test_the_palette_can_quit_the_app():
    t = app_tester().press("ctrl+p").type("quit").press("enter")
    assert not t.running


def test_the_palette_opens_the_help_panel():
    t = app_tester().press("ctrl+p").type("help").press("enter")
    assert "─ Keys ─" in t.screen()


def test_a_shortcut_of_the_app_wins_over_the_palette_key():
    own = Update()
    own.key("ctrl+p", help="print")(add)
    t = Tester(App(Notes(), own, view), (80, 16)).press("ctrl+p")
    assert t.model.count == 1 and t.dialog is None


def test_none_turns_the_palette_off():
    t = app_tester(AppKeys(palette=None)).press("ctrl+p")
    assert t.dialog is None


def test_the_app_keys_wait_while_a_dialog_is_open():
    t = app_tester().press("ctrl+p", "?")
    assert t.dialog is not None and "─ Keys ─" not in t.screen()


def test_an_app_without_shortcuts_still_lists_the_widget_keys():
    t = Tester(App(Notes(), view), (80, 16)).press("?")
    assert "select" in t.screen()



def test_esc_closes_the_help_panel():
    t = app_tester().press("?")
    assert "─ Keys ─" in t.screen()
    assert "─ Keys ─" not in t.press("esc").screen()


def test_esc_closes_the_help_panel_before_the_apps_own_esc_shortcut():
    own = Update()
    own.key("esc")(reset)
    t = Tester(App(Notes(count=3), own, view), (80, 16)).press("?", "esc")
    assert "─ Keys ─" not in t.screen() and t.model.count == 3
    assert t.press("esc").model.count == 0  # the panel is closed: esc is the app's again


def test_the_help_key_still_toggles_the_panel():
    t = app_tester().press("?", "?")
    assert "─ Keys ─" not in t.screen()
