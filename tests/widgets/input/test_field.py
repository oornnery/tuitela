"""Text editing in Field: undo, selection, words, search and Input/TextArea drawing."""

import random

import pytest

from tuitela import App, Button, Col, Field, Footer, Input, Key, Model, Paste, Style, Text, TextArea, Update, Viewport
from tuitela.core.keys import KeyParser
from tuitela.core.state import HISTORY_LIMIT, Edit
from tuitela.render.node import render
from tuitela.render.style import REVERSE
from tuitela.testing import Tester
from tuitela.widgets.common import SELECTED_TEXT


def keys(field: Field, *names: str) -> Field:
    for name in names:
        field = field.handle(Key(name))
    return field


def typed(text: str, field: Field | None = None) -> Field:
    return keys(field or Field(), *text)


# ---------------------------------------------------------------- undo / redo


def test_undo_groups_a_word_and_breaks_on_whitespace():
    f = typed("ab cd")
    f = keys(f, "ctrl+z")
    assert f.value == "ab " and f.cursor == 3
    f = keys(f, "ctrl+z")
    assert f.value == "" and keys(f, "ctrl+z") == f


def test_undo_group_breaks_on_any_other_key():
    f = keys(typed("ab"), "left", "right", *"cd")
    assert keys(f, "ctrl+z").value == "ab"


def test_redo_and_new_edit_clears_redo():
    f = keys(typed("ab cd"), "ctrl+z", "ctrl+z", "ctrl+y")
    assert f.value == "ab "
    assert keys(f, "ctrl+y").value == "ab cd"
    assert keys(f, "x", "ctrl+y").value == "ab x"


def test_history_is_bounded_and_ignored_by_equality():
    f = Field()
    for _ in range(HISTORY_LIMIT + 50):
        f = keys(f, " ")  # each space is one step
    assert len(f.undo_stack) == HISTORY_LIMIT
    assert f == Field(" " * (HISTORY_LIMIT + 50))


def test_undo_backspace_and_paste():
    f = keys(typed("abc"), "backspace").handle(Paste("XY"))
    assert f.value == "abXY"
    assert keys(f, "ctrl+z").value == "ab" and keys(f, "ctrl+z", "ctrl+z").value == "abc"


def test_undo_steps_keep_the_edits_not_copies_of_the_text():
    big = "line\n" * 10_000
    f = Field(big, cursor=len(big) // 2, multiline=True)
    for _ in range(50):
        f = keys(f, "left", "x")
    assert len(f.undo_stack) == 50 and sum(step.size for step in f.undo_stack) == 50
    assert f.undo_stack[-1].edits == (Edit(len(big) // 2 - 1, "", "x"),)
    assert keys(f, *["ctrl+z"] * 50).value == big
    assert keys(f, *["ctrl+z"] * 50, *["ctrl+y"] * 50).value == f.value


def test_set_text_keeps_only_the_changed_part_for_undo():
    old = "a" * 10_000 + "middle" + "b" * 10_000
    f = Field(old).set_text(old.replace("middle", "MID"))
    assert f.undo_stack[-1].edits == (Edit(10_000, "middle", "MID"),)
    assert f.cursor == len(f.value) and keys(f, "ctrl+z").value == old
    same = Field("aaa").set_text("aa")  # shared start and end overlap: one character goes
    assert same.value == "aa" and keys(same, "ctrl+z").value == "aaa"


def test_squash_joins_steps_into_one_that_undoes_at_once():
    f = Field("hello world", cursor=0)
    depth = len(f.undo_stack)
    f = keys(f, "X", "Y", "home", "delete", "end", "backspace")
    f = f.squash(depth)
    assert f.value == "Yhello worl" and len(f.undo_stack) == 1
    assert len(f.undo_stack[0].edits) == 2  # the edits at the start join; the one at the end stays apart
    assert keys(f, "ctrl+z").value == "hello world" and keys(f, "ctrl+z").cursor == 0
    assert keys(f, "ctrl+z", "ctrl+y").value == "Yhello worl"


@pytest.mark.parametrize("seed", range(20))
def test_squashed_random_edits_undo_and_redo_exactly(seed):
    rng = random.Random(seed)
    f = Field("".join(rng.choice("ab\n") for _ in range(30)), multiline=True)
    first = f.value
    for _ in range(15):
        a = rng.randrange(len(f.value) + 1)
        b = rng.randrange(a, min(len(f.value), a + 4) + 1)
        f = f.set(anchor=a, cursor=b).paste(rng.choice(("", "x", "yz", "\n")))
    last = f.squash(0)
    assert len(last.undo_stack) <= 1
    assert keys(last, "ctrl+z").value == first and keys(last, "ctrl+z", "ctrl+y").value == f.value


# ---------------------------------------------------------------- selection


def test_shift_arrows_select_and_typing_replaces():
    f = keys(Field("hello world"), "home", "shift+right", "shift+right")
    assert f.selection == (0, 2) and f.selected_text == "he"
    f = keys(f, "X")
    assert (f.value, f.cursor, f.selection) == ("Xllo world", 1, None)


def test_shift_home_end_and_collapse_with_arrows():
    f = keys(Field("abcdef", 3), "shift+end")
    assert f.selected_text == "def"
    assert keys(f, "left").cursor == 3 and keys(f, "left").selection is None
    f = keys(Field("abcdef", 3), "shift+home")
    assert f.selected_text == "abc" and keys(f, "right").cursor == 3


def test_backspace_and_delete_remove_selection():
    f = keys(Field("abcdef", 1), "shift+right", "shift+right")
    assert keys(f, "backspace").value == "adef"
    assert keys(f, "delete").value == "adef"


def test_select_all_copy_and_cut():
    f = keys(Field("word"), "ctrl+a")
    assert f.selection == (0, 4) and f.copy() == "word"
    rest, text = f.cut()
    assert text == "word" and rest.value == "" and keys(rest, "ctrl+z").value == "word"
    assert Field("x").cut() == (Field("x"), "")


def test_ctrl_a_is_no_longer_home_and_home_still_is():
    assert keys(Field("abc"), "home").cursor == 0
    assert keys(Field("abc"), "ctrl+a").cursor == 3
    assert keys(Field("abc", 0), "ctrl+e").cursor == 3


def test_paste_replaces_selection():
    f = keys(Field("one two"), "ctrl+a").handle(Paste("three"))
    assert f.value == "three" and f.selection is None


def test_paste_respects_max_length_over_selection():
    f = keys(Field("abc", max_length=4), "shift+left").paste("XYZ")
    assert f.value == "abXY"


def test_multiline_shift_up_down():
    f = keys(Field("ab\ncd", multiline=True), "shift+up")
    assert f.selected_text == "\ncd" and keys(f, "shift+down").selection is None


# ---------------------------------------------------------------- words


def test_ctrl_left_right_jump_by_word():
    f = Field("foo bar.baz")
    assert keys(f, "ctrl+left").cursor == 8
    assert keys(f, "ctrl+left", "ctrl+left").cursor == 4
    assert keys(f, "home", "ctrl+right").cursor == 3
    assert keys(f, "home", "ctrl+shift+right").selected_text == "foo"


def test_delete_words():
    assert keys(Field("foo bar  "), "ctrl+w").value == "foo "
    assert keys(Field("foo bar"), "ctrl+backspace").value == "foo "
    assert keys(Field("foo bar"), "alt+backspace").value == "foo "
    assert keys(Field("foo bar", 0), "ctrl+delete").value == " bar"


# ---------------------------------------------------------------- search


def test_find_selects_next_match_and_wraps():
    f = Field("ab ab ab", 0).find("ab")
    assert f.selection == (0, 2)
    f = f.find("ab").find("ab")
    assert f.selection == (6, 8)
    assert f.find("ab").selection == (0, 2)


def test_find_backwards_and_not_found():
    f = Field("ab ab ab").find("ab", backwards=True)
    assert f.selection == (6, 8)
    assert f.find("ab", backwards=True).selection == (3, 5)
    assert Field("ab", 0).find("ab", backwards=True).selection == (0, 2)
    g = Field("abc")
    assert g.find("zz") is g and g.find("") is g


# ---------------------------------------------------------------- handles


@pytest.mark.parametrize("name", ["shift+left", "shift+right", "shift+home", "shift+end", "ctrl+left",
                                  "ctrl+right", "ctrl+shift+left", "ctrl+w", "ctrl+backspace", "alt+backspace",
                                  "ctrl+delete", "ctrl+a", "ctrl+e", "ctrl+z", "ctrl+y", "home", "end"])
def test_handles_new_keys(name):
    assert Field().handles(Key(name))


def test_handles_rejects_app_keys_and_accepts_paste():
    f = Field()
    assert not f.handles(Key("ctrl+c")) and not f.handles(Key("shift+tab")) and not f.handles(Key("shift+up"))
    assert Field(multiline=True).handles(Key("shift+up")) and Field(multiline=True).handles(Key("shift+down"))
    assert f.handles(Paste("x"))


# ---------------------------------------------------------------- KeyParser


def test_parser_reports_ctrl_and_shift_keys():
    events = KeyParser().feed(b"\x1b[1;5D\x1b[1;5C\x1b[3;5~\x1b[1;2H\x1b[1;6D\x08\x7f\x1b\x7f\x1a\x19")
    assert [getattr(e, "name", e) for e in events] == ["ctrl+left", "ctrl+right", "ctrl+delete", "shift+home",
                                        "ctrl+shift+left", "backspace", "backspace", "alt+backspace",
                                        "ctrl+z", "ctrl+y"]


def test_parser_keeps_paste_and_escape_behavior():
    p = KeyParser()
    assert p.feed(b"\x1b[200~a\nb") == []
    assert p.feed(b"c\x1b[201~x") == [Paste("a\nbc"), Key("x")]
    assert p.feed(b"\x1b") == [] and p.flush() == [Key("esc")]
    assert [getattr(e, "name", e) for e in p.feed(b"\x1bx\r\t\x00")] == ["alt+x", "enter", "tab", "ctrl+space"]


# ---------------------------------------------------------------- drawing


def selected(buf, y: int = 0) -> str:
    sel = SELECTED_TEXT.cell
    return "".join(buf.chars[y * buf.w + x] for x in range(buf.w) if buf.styles[y * buf.w + x] == sel)


def test_input_draws_selection():
    f = keys(Field("hello", 3), "shift+end")
    buf = render(Input(f), 10, 1)
    assert selected(buf) == "lo"  # the cursor (end) is not part of the selection
    assert Style(fg="$bg", bg="$primary") == SELECTED_TEXT


def test_input_scrolls_with_prefix_and_suffix():
    f = Field("0123456789abcdef")
    assert render(Input(f, prefix="> ", suffix=" <"), 10, 1).lines()[0] == "> bcdef  <"
    assert render(Input(keys(f, "home"), prefix="> ", suffix=" <"), 10, 1).lines()[0] == "> 012345 <"


def test_input_keeps_cursor_visible_with_wide_chars():
    buf = render(Input(Field("日本語テキスト")), 6, 1)
    assert buf.lines()[0] == "スト"
    assert buf.styles[4][2] & REVERSE
    buf = render(Input(Field("日本語", 1)), 3, 1)  # cursor on a wide character
    assert buf.lines()[0] == "本" and buf.styles[0][2] & REVERSE


def test_textarea_draws_selection_with_syntax_and_wide_line():
    f = keys(Field("x = 1\n日本 y", 0, multiline=True), "shift+down", "shift+right", "shift+right")
    assert f.selected_text == "x = 1\n日本"
    buf = render(TextArea(f, language="python").pin(False), 12, 2)
    assert selected(buf, 0).startswith("x = 1")
    assert selected(buf, 1) == "日本"
    assert buf.lines()[1] == "日本 y"


def test_textarea_horizontal_scroll_does_not_split_wide_chars():
    buf = render(TextArea(Field("日本語日本語", multiline=True)), 5, 1)
    assert buf.lines()[0] == "本語"
    assert buf.styles[4][2] & REVERSE


@pytest.mark.parametrize("node", [Input("", placeholder="abc"), TextArea("", placeholder="abc")])
def test_placeholder_keeps_first_letter_under_cursor(node):
    buf = render(node, 6, 1)
    assert buf.lines()[0] == "abc"
    assert buf.styles[0][2] & REVERSE


def test_textarea_placeholder_cursor_after_gutter():
    buf = render(TextArea("", placeholder="abc", line_numbers=True), 8, 1)
    assert buf.lines()[0] == "1 abc"
    assert buf.styles[2][2] & REVERSE and not buf.styles[3][2] & REVERSE


def test_focused_field_places_the_terminal_cursor_and_an_unfocused_one_does_not():
    buf = render(Col(Text("title"), Input(Field("hello")).pin(True)), 20, 3)
    assert buf.cursor == (5, 1, "bar")  # after the text, on the field's row
    assert render(Input(Field("hello")).pin(False), 20, 1).cursor is None
    assert render(Input(Field(""), placeholder="type…").pin(True), 20, 1).cursor == (0, 0, "bar")
    area = render(TextArea(Field("one\ntwo", multiline=True)).pin(True), 20, 4)
    assert area.cursor == (3, 1, "bar")
    scrolled = render(Viewport(Col(Text("a"), Text("b"), Input(Field("x")).pin(True)), 1), 20, 2)
    assert scrolled.cursor == (1, 1, "bar")  # follows the field inside a scrolled area


def test_a_wrapped_text_area_breaks_long_lines_at_spaces_and_follows_the_cursor():
    from tuitela.widgets.input.field import wrap_starts

    assert wrap_starts("hello world this is long", 10) == (0, 6, 12, 20)
    assert wrap_starts("abcdefghijk", 6) == (0, 5, 10) and wrap_starts("", 5) == (0,)
    text = "hello world this is long\nend"
    area = TextArea(Field(text, multiline=True), wrap=True, line_numbers=True).pin(True)
    assert area.measure(12) == (12, 5)
    lines = render(area, 12, 5).lines()
    assert [ln.rstrip() for ln in lines] == ["1 hello", "  world", "  this is", "  long", "2 end"]
    at_end = render(TextArea(Field(text, cursor=24, multiline=True), wrap=True).pin(True), 10, 2)
    assert at_end.lines()[1].startswith("long") and (at_end.cursor or ())[:2] == (4, 1)  # scrolled to the cursor's row
    assert render(TextArea(Field(text, multiline=True)).pin(True), 10, 2).lines()[0] == "hello worl"


def slow_wrap_starts(line: str, width: int) -> tuple[int, ...]:
    """The character by character definition `wrap_starts` must agree with."""
    room = max(1, width - 1)
    starts, used, space = [0], 0, -1
    for i, ch in enumerate(line):
        if used + 1 > room and i > starts[-1]:
            cut = space + 1 if space >= starts[-1] else i
            starts.append(cut)
            used = i - cut
            space = -1
        used += 1
        if ch == " ":
            space = i
    return tuple(starts)


@pytest.mark.parametrize("width", [1, 2, 3, 7, 20, 80])
def test_wrap_starts_of_ascii_text_matches_the_character_by_character_rule(width):
    from tuitela.widgets.input.field import wrap_starts

    for line in ("", " ", "   ", "a b  c   d", "x" * 50, "word " * 30, " lead and trail ", "ab cdefghijklmnop q rs "):
        assert wrap_starts(line, width) == slow_wrap_starts(line, width), (line, width)


def test_a_huge_wrapped_line_styles_only_the_rows_on_screen(monkeypatch):
    """One 200k-character line: the styles built per frame cover the visible rows, not the whole line."""
    styled = []
    cells = TextArea._cells

    def spy(self, *args):
        out = cells(self, *args)
        styled.append(len(out))
        return out

    monkeypatch.setattr(TextArea, "_cells", spy)
    text = "lorem ipsum dolor " * 11_000
    buf = render(TextArea(Field(text, cursor=len(text) // 2, multiline=True), wrap=True).pin(True), 40, 6)
    assert sum(styled) <= 40 * 6
    assert buf.lines()[0].strip() and buf.cursor is not None


def test_a_wrapped_text_area_in_the_middle_of_a_long_line_draws_the_cursor_row():
    text = "".join(f"w{i:04d} " for i in range(2000))
    cursor = text.index("w1000")
    buf = render(TextArea(Field(text, cursor=cursor, multiline=True), wrap=True).pin(True), 31, 4)
    assert "w1000" in "".join(buf.lines())
    assert buf.cursor is not None and buf.cursor[1] < 4


# ---------------------------------------------------------------- leaving a TextArea with the keyboard


class Note(Model):
    title: Field = Field()
    body: Field = Field()  # a single-line Field: the TextArea still edits it as multiline
    left: int = 0


def cancel_note(m: Note) -> Note:
    return m.set(left=m.left + 1)


def press_ok(m: Note) -> Note:
    return m


def note_view(m: Note):
    return Col(Input(m.title), TextArea(m.body, height=2), Button("ok", on_click=press_ok), Footer())


def cancelable_view(m: Note):
    return Col(Input(m.title), TextArea(m.body, height=2, on_cancel=cancel_note), Footer())


@pytest.mark.parametrize("body", [Field(), Field(multiline=True)])
def test_shift_tab_leaves_a_text_area_where_tab_indents(body: Field):
    t = Tester(App(Note(body=body), Update(), note_view), (40, 6)).press("tab")
    assert t.focus == ("body",)
    t.press("tab")
    assert t.model.body.value == "    " and t.focus == ("body",)
    t.press("shift+tab")
    assert t.focus == ("title",) and t.model.body.value == "    "


def test_the_footer_shows_how_to_leave_a_text_area_while_it_has_the_focus():
    t = Tester(App(Note(), Update(), note_view), (40, 6))
    assert "⇧tab leave" not in t.screen()
    t.press("tab")
    assert "⇧tab leave" in t.screen()


def test_esc_still_cancels_a_text_area_with_on_cancel():
    t = Tester(App(Note(), Update(), cancelable_view), (40, 6)).press("tab", "esc")
    assert t.model.left == 1 and t.focus == ("body",)
