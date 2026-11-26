"""The command line look: suggestions in columns over the whole width with a help box for the marked one, in an
`Autocomplete(columns=True)` and over the `:` prompt of a `ModalEditor(commands=...)`."""

from tuitela import (
    App,
    Autocomplete,
    Col,
    Field,
    Key,
    ModalEditor,
    ModalEditorState,
    Model,
    Spacer,
    Text,
    Update,
    fuzzy_filter,
    fx,
    render_to_string,
)
from tuitela.testing import Tester

COMMANDS = (("write", "Write changes to disk."), ("write-quit", "Write changes to disk and close the view."),
            ("quit", "Close the current view."), ("open", "Open a file from disk."), ("theme", "Change the theme."),
            ("reload", "Discard changes and reload."))


class Shell(Model):
    draft: Field = Field()
    menu: int = 0
    editor: ModalEditorState = ModalEditorState(rows=4).load("one\ntwo\n")

    @property
    def rows(self) -> tuple[tuple[str, str], ...]:
        return tuple(c for c in COMMANDS if c[0].startswith(self.draft.value))


def next_row(m: Shell) -> Shell:
    return m.set(menu=(m.menu + 1) % len(m.rows))


def line_view(m: Shell):
    yield Text("page")
    yield Spacer()
    yield Autocomplete(m.draft, suggestions=m.rows, index=m.menu, columns=True, max_rows=2)


def line_app(size=(60, 10)) -> Tester:
    return Tester(App(Shell(), Update.from_keys({"down": next_row}), line_view), size)


def test_columns_lists_the_names_over_the_field_with_a_help_box_for_the_marked_one():
    lines = line_app().screen().splitlines()
    grid = [line for line in lines if "write" in line and "│" not in line]
    assert len(grid) == 2 and "write" in grid[0] and "quit" in grid[0] and "write-quit" in grid[1]  # two rows of names
    box = next(i for i, line in enumerate(lines) if "Write changes to disk." in line)
    assert lines[box - 1].startswith("┌") and lines[box + 1].startswith("└")
    assert box < lines.index(grid[0]) and lines.index(grid[1]) == 8  # help, then the names, then the field (row 9)


def test_columns_help_follows_the_marked_name():
    t = line_app()
    t.press("down")
    assert "Write changes to disk and close the view." in t.screen()
    t.type("th")
    assert "Change the theme." in t.screen() and "write" not in t.screen()


def test_columns_names_are_click_targets_by_their_index_in_all_the_rows():
    t = Tester(App(Shell(), Update(), line_view), (60, 10))
    regions = [target for target, _ in t.app._last.regions if isinstance(target, tuple) and len(target) == 2]
    assert sorted(i for _, i in regions if isinstance(i, int)) == list(range(len(COMMANDS)))


def ran(m: Shell, _cmd) -> Shell:
    return m


def editor_view(m: Shell):
    return Col(ModalEditor(m.editor, on_command=ran, commands=COMMANDS, grow=1))


def test_the_editor_prompt_shows_its_commands_in_columns_and_a_help_box():
    t = Tester(App(Shell(), Update(), editor_view), (60, 12))
    assert "write-quit" not in t.screen()
    t.press(":")
    assert all(name in t.screen() for name, _ in COMMANDS) and "┌" not in t.screen()  # nothing typed: no help yet
    t.type("wr")
    screen = t.screen()
    assert "Write changes to disk." in screen and "theme" not in screen and "write-quit" in screen


def test_tab_completes_the_command_being_typed_in_the_editor():
    t = Tester(App(Shell(), Update(), editor_view), (60, 12))
    t.press(":").type("th").press("tab")
    assert t.model.editor.prompt.value == "theme"
    t.press("esc")
    assert "Change the theme." not in t.screen()


def test_the_editor_status_line_carries_the_apps_info_beside_the_position():
    state = ModalEditorState(rows=3).load("one\ntwo\n")
    line = render_to_string(ModalEditor(state, info="python · 2 lines · utf-8"), 60, 4).splitlines()[-1]
    assert line.startswith(" NORMAL ") and line.rstrip().endswith("python · 2 lines · utf-8  1:1")
    typing = render_to_string(ModalEditor(state.handle(Key(":")), info="python · 2 lines · utf-8"), 60, 4)
    assert "python" not in typing.splitlines()[-1]  # the prompt takes the line while a command is typed


def test_the_editor_matches_its_commands_by_scattered_letters_best_first():
    t = Tester(App(Shell(), Update(), editor_view), (60, 12))
    t.press(":").type("wq")  # no command starts with "wq": the letters match write-quit in order
    screen = t.screen()
    assert "write-quit" in screen and "Write changes to disk and close the view." in screen and "theme" not in screen
    t.press("tab")
    assert t.model.editor.prompt.value == "write-quit"
    t.press("esc", ":").type("wr")
    names = next(line for line in t.screen().splitlines() if "write-quit" in line)
    assert names.index("write ") < names.index("write-quit")  # the closer match comes first


def test_fuzzy_filter_keeps_the_rows_whose_letters_appear_in_order_best_first():
    rows = (("write", "w"), ("write-quit", "wq"), ("quit", "q"), ("theme", "t"))
    assert [name for name, _ in fuzzy_filter("wq", rows)] == ["write-quit"]
    assert [name for name, _ in fuzzy_filter("wr", rows)] == ["write", "write-quit"]  # the shorter one first
    assert fuzzy_filter("", rows) == list(rows)  # nothing typed: every row, in its order
    assert fuzzy_filter("th", ["theme", "path"]) == ["theme", "path"]  # plain strings too


class Files(Model):
    opened: str = ""


def opened(m: Files, path: str) -> Files:
    return m.set(opened=path)


def open_finder(m: Files):
    return m, fx.find(("app.py", "view.py", "README.md"), on_pick=opened, preview=about_file, boxed=True)


def about_file(path: str) -> Text:
    return Text(f"about {path}")


def test_a_boxed_find_dialog_is_two_boxes_with_no_window_around_them():
    t = Tester(App(Files(), Update.from_keys({"f": open_finder}), notes_view_of_files), (70, 16))
    t.press("f")
    lines = t.screen().splitlines()
    top = next(i for i, line in enumerate(lines) if line.count("┌") == 2)  # the list and the preview, side by side
    assert "─ Find ─" not in t.screen() and "enter pick" not in t.screen()  # no window title, no line of keys
    assert "─ app.py ─" in lines[top] and "about app.py" in t.screen()
    t.type("vi").press("enter")
    assert t.model.opened == "view.py" and t.dialog is None


def notes_view_of_files(m: Files):
    return Text(f"opened {m.opened or '-'}")
