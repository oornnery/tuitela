"""Extra widgets: split panes, menus, choices, pick dialogs and timers."""

from datetime import date
from pathlib import Path

import pytest

from tuitela import (
    App,
    Autocomplete,
    Cancelled,
    Changed,
    Click,
    Closed,
    Field,
    Key,
    MouseMove,
    Picked,
    Release,
    Setting,
    Table,
    Text,
    Update,
    render,
    render_to_string,
    settings,
)
from tuitela.layout.menu import Menu, MenuItem, MenuState, menu
from tuitela.layout.panes import SplitPane, SplitState, Tooltip
from tuitela.testing import Tester
from tuitela.widgets.choices import (
    ClosableTabs,
    KeyValueEditor,
    KeyValueState,
    MultiSelect,
    MultiSelectState,
    RadioGroup,
    Stepper,
)
from tuitela.widgets.dialogs import pick_color, pick_date, pick_file
from tuitela.widgets.timers import Countdown, Gauge, Heatmap, Stopwatch, format_duration


def keys(*names):
    return [Key(n) for n in names]


def run_dialog(cmd, size=(80, 24)):
    got = []
    update = Update()
    update.key("o")(lambda m: (m, cmd))
    update.on((Picked, Cancelled))(lambda m, msg: got.append(msg) or m)
    return Tester(App(0, update, lambda m: Text("background")), size=size), got


# ---------------------------------------------------------------- panes


def press_all(state, *keys):
    for name in keys:
        state = state.handle(Key(name))
    return state


def test_split_pane_renders_both_sides_and_divider_target():
    pane = SplitPane(Text("left"), Text("right"), ratio=0.5, id="split")
    buf = render(pane, 21, 3)
    lines = buf.lines()
    assert lines[0].startswith("left") and "│" in lines[0] and lines[0].rstrip().endswith("right")
    assert buf.target_at(10, 1) == ("split", "divider")


def test_split_pane_vertical_stacks_panes():
    out = render_to_string(SplitPane(Text("top"), Text("bottom"), ratio=0.5, vertical=True), 10, 5)
    lines = out.split("\n")
    assert lines[0] == "top" and lines[2] == "─" * 10 and lines[3] == "bottom"


def test_split_pane_rejects_invalid_ratio():
    with pytest.raises(ValueError):
        SplitPane(Text("a"), Text("b"), ratio=1.5)


def test_split_state_keyboard_and_drag():
    s = SplitState(id="split")
    assert s.handle(Key("ctrl+right")).ratio > s.ratio
    assert s.handle(Key("ctrl+up")).ratio == s.ratio  # only ←/→ when side by side
    for _ in range(20):
        s = s.handle(Key("ctrl+left"))
    assert s.ratio == pytest.approx(0.1)  # lower limit
    s = SplitState(id="split").handle(Click(10, 1, target=("split", "divider")))
    assert s.dragging
    buf = render(SplitPane(Text("a"), Text("b"), ratio=s.ratio, dragging=s.dragging, id="split"), 21, 3)
    s = s.handle(MouseMove(15, 1, "left", target=buf.target_at(15, 1)))
    assert s.ratio == pytest.approx(0.75)
    assert not s.handle(Click(0, 0, target=None)).dragging


def test_tooltip_floats_only_when_shown():
    assert "hint" not in render_to_string(Tooltip(Text("button"), "hint", show=False), 20, 3)
    out = render_to_string(Tooltip(Text("button"), "hint", show=True), 20, 3).split("\n")
    assert out[0] == "button" and "hint" in out[1]


def test_menu_renders_separator_shortcuts_and_skips_disabled():
    items = ["Open", ("Save", "ctrl+s"), None, MenuItem("Delete", disabled=True), "Quit"]
    state = MenuState(items=items)
    buf = render(Menu(state.items, state.index, id="m"), 24, 5)
    lines = buf.lines()
    assert "Save" in lines[1] and lines[1].endswith("ctrl+s") and "─" in lines[2]
    assert buf.target_at(2, 1) == ("m", 1) and buf.target_at(2, 3) is None
    state = state.handle(Key("down")).handle(Key("down"))
    assert state.current.label == "Quit"  # skipped the separator and the disabled item


def test_menu_state_rejects_menu_without_enabled_items():
    with pytest.raises(ValueError):
        MenuState(items=[None, MenuItem("x", disabled=True)])


def test_menu_dialog_picks_and_cancels():
    t, got = run_dialog(menu(["Copy", "Paste", None, "Quit"], tag="ctx", at=(5, 3)))
    t.press("o")
    assert "Copy" in t.screen().split("\n")[4]
    t.press("down", "enter")
    t.press("o").click(("menu", 3))
    t.press("o", "esc")
    assert got == [Picked("ctx", "Paste"), Picked("ctx", "Quit"), Cancelled("ctx")]


# ---------------------------------------------------------------- choices


def test_radio_group_marks_selected_and_targets():
    buf = render(RadioGroup(["cash", "card"], 1, focused=True, id="pay"), 20, 2)
    assert buf.lines() == ["( ) cash", "(●) card"]
    assert buf.target_at(1, 1) == ("pay", 1)


def test_multi_select_state_and_render():
    s = MultiSelectState(count=3)
    s = s.handle(Key(" ")).handle(Key("down")).handle(Key("down")).handle(Key(" "))
    assert s.chosen == frozenset({0, 2}) and s.cursor == 2
    assert s.handle(Key("a")).chosen == frozenset({0, 1, 2})
    assert s.handle(Key("n")).chosen == frozenset()
    assert s.handles(Key(" ")) and not s.handles(Key("x"))
    lines = render_to_string(MultiSelect(["a", "b", "c"], s), 20, 3).split("\n")
    assert lines[0].endswith("[✓] a") and lines[1].endswith("[ ] b") and lines[2].startswith("›")


def test_stepper_shows_done_current_pending():
    out = render_to_string(Stepper(["Account", "Address", "Payment"], 1), 60, 1)
    assert out.index("✓ Account") < out.index("● Address") < out.index("○ Payment")
    with pytest.raises(ValueError):
        Stepper(["a"], 3)


def test_key_value_state_editing():
    s = KeyValueState()
    assert len(s.rows) == 1 and s.col == 1
    for k in keys("H", "o", "s", "t", "tab", "x", "enter", "A", "tab", "1"):
        s = s.handle(k)
    assert s.pairs() == (("Host", "x"), ("A", "1"))
    s = s.set(col=0).handle(Key(" "))
    assert s.pairs() == (("Host", "x"),)  # a disabled row is left out
    s = s.handle(Key("ctrl+d"))
    assert len(s.rows) == 1 and s.row == 0
    assert (s.row, s.col) == (0, 0)
    assert (s.handle(Key("tab")).col, s.handle(Key("shift+tab")).col) == (1, 0)


def test_key_value_editor_renders_rows():
    s = KeyValueState().handle(Key("a")).handle(Key("tab")).handle(Key("b"))
    out = render_to_string(KeyValueEditor(s), 30, 3)
    assert "key" in out and "[✓]" in out and "a" in out and "b" in out


def test_closable_tabs_close_target_is_separate():
    buf = render(ClosableTabs(["one", "two"], 0, id="tabs"), 30, 2)
    line = buf.lines()[0]
    assert "one ×" in line and "two ×" in line
    close = line.index("×")
    assert buf.target_at(close, 0) == ("tabs", "close", 0)
    assert buf.target_at(1, 0) == ("tabs", 0)


# ---------------------------------------------------------------- pick dialogs


def test_pick_file_navigates_filters_and_picks(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("x")
    (tmp_path / "readme.txt").write_text("x")
    (tmp_path / ".hidden").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, tag="file"))
    t.press("o")
    screen = t.screen()
    assert "docs" in screen and "readme.txt" in screen and ".hidden" not in screen
    t.press("enter")  # opens docs (first item)
    assert "guide.md" in t.screen()
    t.press("down", "enter")
    assert got[-1] == Picked("file", tmp_path / "docs" / "guide.md")
    t.press("o").type("read").press("enter")
    assert got[-1] == Picked("file", tmp_path / "readme.txt")
    t.press("o", "esc")
    assert got[-1] == Cancelled("file")


def test_pick_file_only_dirs_and_unreadable(tmp_path: Path):
    (tmp_path / "a").mkdir()
    (tmp_path / "f.txt").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, tag="dir", only_dirs=True))
    t.press("o")
    assert "f.txt" not in t.screen()
    t.press("enter")
    assert got[-1] == Picked("dir", tmp_path / "a")
    with pytest.raises(ValueError):
        pick_file(tmp_path / "f.txt", tag="x")
    t, _ = run_dialog(pick_file(tmp_path / "a", tag="x"))
    t.press("o")
    assert "empty folder" in t.screen()


def test_pick_date_moves_and_picks():
    t, got = run_dialog(pick_date(date(2024, 1, 31), tag="day"))
    t.press("o")
    assert "january 2024" in t.screen()
    t.press("pgdn", "enter")  # february has no 31st: goes to the 29th
    t.press("o", "right", "down", "enter")
    t.press("o", "left", "up", "pgup", "enter")
    assert got == [Picked("day", date(2024, 2, 29)), Picked("day", date(2024, 2, 8)),
                   Picked("day", date(2023, 12, 23))]


def test_pick_color_grid_and_preview():
    with pytest.raises(ValueError):
        pick_color("blue", tag="color")
    t, got = run_dialog(pick_color("#7aa2f7", tag="color"))
    t.press("o")
    assert "#7aa2f7" in t.screen()
    t.press("enter")
    t.press("o", "right", "enter")
    assert got[0].value.startswith("#") and len(got[0].value) == 7
    assert got[1].value != got[0].value


# ---------------------------------------------------------------- timers


def test_format_duration():
    assert format_duration(0) == "00:00"
    assert format_duration(65.9) == "01:05"
    assert format_duration(3723) == "1:02:03"
    with pytest.raises(ValueError):
        format_duration(-1)


def test_stopwatch_is_deterministic():
    s = Stopwatch()
    assert s.tick(5).elapsed == 0  # a stopped watch does not count
    s = s.start().tick(1.5).tick(1)
    assert s.elapsed == 2.5 and s.running
    s = s.pause().tick(10)
    assert s.elapsed == 2.5 and s.reset().elapsed == 0
    with pytest.raises(ValueError):
        s.tick(-1)


def test_countdown_stops_at_zero():
    c = Countdown(10).start().tick(4)
    assert c.remaining == 6 and c.ratio == pytest.approx(0.4)
    c = c.tick(100)
    assert c.remaining == 0 and c.done and not c.running
    assert c.reset().remaining == 10
    with pytest.raises(ValueError):
        Countdown(0)


def test_gauge_draws_braille_arc_and_label():
    out = render_to_string(Gauge(0.5, label="cpu"), 20, 6)
    assert any("⠀" < ch <= "⣿" for ch in out)
    assert "cpu 50%" in out
    with pytest.raises(ValueError):
        Gauge(2)


def test_heatmap_grid_and_days():
    out = render_to_string(Heatmap([[0, 1, 2], [3, 4, 5]]), 10, 2).split("\n")
    assert out[0].count("■") == 3 and out[1].count("■") == 3
    days = {date(2024, 1, 1): 3, date(2024, 1, 10): 1}  # a monday and the wednesday of the following week
    out = render_to_string(Heatmap(days), 20, 7).split("\n")
    assert len(out) == 7 and out[0].count("■") == 2


BAR = [("File", ["Open", ("Save", "ctrl+s"), ("Export", ["PNG", "SVG"])]), ("Help", ["About"])]


def test_menu_bar_opens_submenus_with_keys_and_picks_the_leaf():
    bar = MenuState(items=BAR, horizontal=True, id="bar")
    assert bar.picked(Key("enter")) is None  # "File" has a submenu: enter opens it, does not pick it
    bar = press_all(bar, "enter", "down", "down", "right")
    assert bar.leaf.current.label == "PNG"
    screen = render_to_string(Menu(bar), 50, 8)
    assert "File" in screen and "Export" in screen and "SVG" in screen
    assert bar.picked(Key("enter")).label == "PNG"
    bar = press_all(bar, "left")  # closes only the inner submenu
    assert bar.leaf.current.label == "Export" and bar.sub is not None
    bar = press_all(bar, "right")
    assert bar.current.label == "File" and bar.leaf.current.label == "PNG"
    bar = press_all(bar, "right")  # PNG has no submenu: the key goes back to the bar, which switches menus
    assert bar.current.label == "Help" and bar.leaf.current.label == "About"
    assert press_all(bar, "esc").sub is None and not press_all(bar, "esc").handles(Key("esc"))


def test_menu_bar_click_and_hover_follow_targets():
    bar = MenuState(items=BAR, horizontal=True, id="bar")
    assert not bar.handles(Click(0, 0, target=("other", 0))) and not bar.handles(Click(0, 0, target=None))
    assert bar.handle(MouseMove(0, 0, target=("bar", 1))).index == 0  # a closed bar does not open on hover
    bar = bar.handle(Click(0, 0, target=("bar", 0)))
    buf = render(Menu(bar), 50, 8)
    assert {("bar", 0), ("bar", 1), ("bar", 0, 0), ("bar", 0, 2)} <= {t for t, _ in buf.regions}
    bar = bar.handle(MouseMove(0, 0, target=("bar", 0, 2)))
    assert bar.leaf.current.label == "PNG"
    assert bar.picked(Click(0, 0, target=("bar", 0, 2))) is None  # an item with a submenu is not a pick
    assert bar.picked(Click(0, 0, target=("bar", 0, 2, 1))).label == "SVG"
    assert bar.handle(Click(0, 0, target=("bar", 0))).sub is None  # clicking again closes it


def test_context_menu_dialog_walks_into_submenu():
    t, got = run_dialog(menu(["Copy", ("More", ["Rename", "Delete"])], tag="ctx", at=(2, 1)))
    t.press("o", "down", "enter", "down")
    assert "Delete" in t.screen()
    t.press("esc")  # closes the submenu, the menu stays open
    assert t.dialog is not None
    t.press("right", "down", "enter")
    assert got == [Picked("ctx", "Delete")]


def test_table_from_records_aligns_numbers_and_from_csv_reads_header(tmp_path):
    table = Table.from_records([{"name": "ana", "years": 31}, {"name": "beatriz", "years": 7}])
    assert table.align == ["left", "right"]
    lines = render_to_string(table, 20, 4).split("\n")
    assert lines[2].rstrip() == "ana         31" and lines[3].rstrip() == "beatriz      7"
    file = tmp_path / "data.csv"
    file.write_text("city;state\nRecife;PE\n\nNatal;RN\n", encoding="utf-8")
    from_file = Table.from_csv(file, delimiter=";", align=("center", "left"))
    assert list(from_file.columns) == ["city", "state"] and from_file.rows == (("Recife", "PE"), ("Natal", "RN"))
    assert Table.from_csv("a,b\n1,2").rows == (("1", "2"),)
    with pytest.raises(ValueError, match="empty"):
        Table.from_csv("")
    with pytest.raises(ValueError, match="align"):
        Table(["a", "b"], [], align=["middle", "left"])
    with pytest.raises(TypeError, match="dict"):
        Table.from_records([("a", 1)])


def test_pick_file_save_names_the_file_and_confirms_overwrite(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "readme.txt").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, tag="save", save=True, name="new.txt"))
    t.press("o")
    assert "Save file" in t.screen() and "new.txt" in t.screen()
    t.press("enter")
    assert got[-1] == Picked("save", tmp_path / "new.txt") and not (tmp_path / "new.txt").exists()
    t.press("o", "tab", "right", "enter")  # tab focuses the folders, → opens docs: it becomes the destination
    assert got[-1] == Picked("save", tmp_path / "docs" / "new.txt")
    t.press("o").click(("file-item", 1))  # clicking a file copies its name
    t.press("enter")
    assert "already exists" in t.screen() and len(got) == 2
    t.press("esc")
    assert t.dialog is not None and "already exists" not in t.screen()
    t.press("enter", "enter")
    assert got[-1] == Picked("save", tmp_path / "readme.txt")
    t.press("o", *["backspace"] * len("new.txt"), "enter")  # no name: nothing is saved
    assert t.dialog is not None and len(got) == 3
    t.type("a/b").press("enter")
    assert t.dialog is not None
    with pytest.raises(ValueError, match="do not go together"):
        pick_file(tmp_path, save=True, only_dirs=True)


def test_settings_dialog_changes_live_and_closes():
    items = [Setting("md", "Markdown", True, help="formats"), Setting("mode", "Mode", "auto", options=("read", "auto"))]
    t, _ = run_dialog(settings(items, tag="cfg"))
    got = []
    t.app.update.on((Changed, Closed))(lambda m, msg: got.append(msg) or m)
    t.press("o", " ")
    assert "formats" in t.screen() and got == [Changed("cfg", "md", False)]
    t.press("left")  # already off: nothing changes, nothing is sent
    t.press("down", "right", "right")
    assert got[1:] == [Changed("cfg", "mode", "read"), Changed("cfg", "mode", "auto")]
    t.click(("setting", 0)).press("esc")
    assert got[-2:] == [Changed("cfg", "md", True), Closed("cfg")] and t.dialog is None
    with pytest.raises(ValueError, match="is not in"):
        Setting("x", "X", "z", options=("a", "b"))
    with pytest.raises(ValueError, match="True or False"):
        Setting("x", "X", "yes")


def test_choice_states_ignore_mouse_messages_instead_of_crashing():
    assert not MultiSelectState(count=2).handles(Release(0, 0))
    assert not KeyValueState().handles(Release(0, 0))


def test_autocomplete_shows_given_suggestions_for_a_plain_field():
    field = Field("/he")
    rows = [("/help", "show help"), ("/hello", "")]
    buf = render(Autocomplete(field, suggestions=rows, index=1, query="/he", id="menu"), 40, 5)
    lines = buf.lines()
    assert lines[0].startswith("/he") and "/help" in lines[1] and "show help" in lines[1] and "/hello" in lines[2]
    assert {("menu", 0), ("menu", 1)} <= {t for t, _ in buf.regions}
    assert "/help" not in render_to_string(Autocomplete(field, suggestions=[]), 40, 5)
    with pytest.raises(ValueError, match="suggestions"):
        Autocomplete(field)
