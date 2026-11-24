"""Save dialog focus, autocomplete clicks on a scrolled list, nested sequence frames apart from labels."""

from pathlib import Path

from tuitela.core.app import App
from tuitela.core.effects import Cancelled, Picked
from tuitela.core.keys import Click
from tuitela.core.state import Model
from tuitela.core.update import Update
from tuitela.graphics.sequence import Sequence, SequenceView, sequence_layout
from tuitela.render.node import Text, render, render_to_string
from tuitela.testing import Tester
from tuitela.widgets.dialogs import pick_file
from tuitela.widgets.suggest import Autocomplete, Suggest

# ---------------------------------------------------------------- save dialog


def save_dialog(tmp_path: Path, name: str):
    got: list = []
    update = Update()
    update.key("o")(lambda m: (m, pick_file(tmp_path, tag="save", save=True, name=name)))
    update.on((Picked, Cancelled))(lambda m, msg: got.append(msg) or m)
    t = Tester(App(0, update, lambda m: Text("background")), (80, 24))
    return t.press("o"), got


def test_save_dialog_arrows_move_the_name_cursor_until_tab_focuses_the_folders(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    t, got = save_dialog(tmp_path, "note.txt")
    t.press("home", "right", "right", "right", "right").type("s")
    assert t.dialog.field.value == "notes.txt" and not t.dialog.expanded
    assert "cursor" in t.screen()  # the footer says what ←/→ do now
    t.press("tab", "right")
    assert t.dialog.in_tree and t.dialog.expanded == {tmp_path / "docs"}
    assert "close/open" in t.screen()
    t.press("left")
    assert not t.dialog.expanded and t.dialog.field.cursor == len("notes")
    t.press("right", "shift+tab", "left").type("!")  # → opened docs again; back in the field, ← moves the cursor
    assert t.dialog.field.value == "note!s.txt"
    t.press("enter")
    assert got == [Picked("save", tmp_path / "docs" / "note!s.txt")]


def test_save_dialog_shows_which_part_has_the_focus(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    t, _ = save_dialog(tmp_path, "a")
    field_focused = t.app._last.styles[:]
    t.press("tab")
    assert t.app._last.styles != field_focused  # the folder row is highlighted, the field's cursor is gone
    t.press("tab")
    assert t.app._last.styles == field_focused


def test_open_dialog_keeps_arrows_on_the_folders(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    got: list = []
    update = Update()
    update.key("o")(lambda m: (m, pick_file(tmp_path, tag="open")))
    update.on((Picked, Cancelled))(lambda m, msg: got.append(msg) or m)
    t = Tester(App(0, update, lambda m: Text("background")), (80, 24)).press("o", "right")
    assert t.dialog.expanded == {tmp_path / "docs"}


# ---------------------------------------------------------------- autocomplete

ITEMS = tuple(f"item{i:02}" for i in range(20))


class M(Model):
    field: Suggest = Suggest(id="ac")


def autocomplete(max_rows: int) -> Tester:
    update = Update()
    update.bind("field", args=lambda m: (ITEMS,))
    return Tester(App(M(), update, lambda m: Autocomplete(m.field, ITEMS, max_rows=max_rows)), (40, 20))


def click_row(t: Tester, label: str) -> Tester:
    y = next(i for i, line in enumerate(t.screen().split("\n")) if line.strip() == label)
    return t.send(Click(2, y))


def test_click_picks_the_row_shown_with_a_custom_max_rows():
    t = autocomplete(3).type("item")
    assert "item02" in t.screen() and "item03" not in t.screen()
    click_row(t, "item02")
    assert t.model.field.value == "item02"


def test_click_picks_the_row_shown_when_the_list_is_scrolled():
    for rows in (3, 6, 10):
        t = autocomplete(rows).type("item").press(*["down"] * 12)
        assert "item12" in t.screen() and "item00" not in t.screen()
        click_row(t, "item11")
        assert t.model.field.value == "item11"


def test_row_targets_carry_the_index_in_all_the_rows():
    s = Suggest(id="ac", field=Suggest().field.set(value="item", cursor=4), index=9)
    buf = render(Autocomplete(s, ITEMS, max_rows=4), 30, 10)
    assert sorted(t[1] for t, _ in buf.regions if isinstance(t, tuple)) == [6, 7, 8, 9]
    assert s.handle(Click(0, 0, target=("ac", 7)), ITEMS).value == "item07"


# ---------------------------------------------------------------- nested sequence frames


def deep(note_on: str = "C") -> Sequence:
    s = Sequence(("A", "B", "C")).note(note_on, "cache note")
    s = s.block("loop", "l").block("alt", "a").block("opt", "o").message("A", "B", "go").end().end().end()
    return s.message("C", "C", "self")


def note_columns(seq: Sequence, who: str, text: str) -> tuple[int, int]:
    lay = sequence_layout(seq)
    c, w = lay.centers[seq.participants.index(who)], len(text) + 4
    return c - w // 2, c - w // 2 + w - 1


def test_three_nested_frames_keep_off_the_neighbours_note():
    seq = deep()
    left, _ = note_columns(seq, "C", "cache note")
    outer = max(f.right for f in sequence_layout(seq).frames)
    assert outer < left - 1  # a blank column between the frame side and the note
    screen = render_to_string(SequenceView(seq), sequence_layout(seq).width, sequence_layout(seq).height)
    assert "│ cache note │" in screen


def test_frames_starting_right_of_a_self_loop_keep_off_its_label():
    seq = Sequence(("A", "B", "C")).message("A", "A", "think")
    seq = seq.block("loop", "l").block("alt", "a").block("opt", "o").message("B", "C", "go").end().end().end()
    lay = sequence_layout(seq)
    label_end = lay.centers[0] + 3 + 1 + len("think") - 1
    assert min(f.left for f in lay.frames) > label_end + 1

