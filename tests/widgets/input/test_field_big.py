"""TextArea and Input with a big text (a 1 MB paste): only what shows is read, styled and drawn."""

from tuitela.core.keys import Key, Paste
from tuitela.core.state import Field
from tuitela.render.node import render, render_to_string
from tuitela.widgets.input.field import Input, TextArea

MANY = "\n".join(f"row {i} " + "abc " * (i % 5) for i in range(20_000))


def area(text: str, cursor: int, **options) -> TextArea:
    return TextArea(Field(text, cursor=cursor, multiline=True), **options)


def test_text_area_shows_the_lines_up_to_the_cursor_with_their_numbers():
    last = MANY.rfind("\n") + 1
    rows = render_to_string(area(MANY, last, line_numbers=True), 30, 3).split("\n")
    assert [r.rstrip() for r in rows] == ["19998 row 19997 abc abc", "19999 row 19998 abc abc abc",
                                          "20000 row 19999 abc abc abc ab"]


def test_wrapped_text_area_wraps_only_the_lines_near_the_cursor():
    text = MANY + "\n" + "long words " * 3
    view = area(text, len(text), wrap=True, line_numbers=True)
    rows = [r.rstrip() for r in render_to_string(view, 20, 5).split("\n")]
    assert rows == ["      abc abc abc", "      abc", "20001 long words", "      long words", "      long words"]
    assert render(view, 20, 5).cursor == (17, 4, "bar")
    assert view.measure(20) == (20, 20_001)  # shortcut: a huge text measures a row per line


def test_a_huge_line_shows_its_end_with_wide_characters():
    line = "漢字" * 50_000 + "end"
    rows = render_to_string(area(line, len(line)), 12, 1)
    assert rows.rstrip().endswith("end") and "漢" in rows


def test_input_with_a_megabyte_paste_shows_the_end_then_the_start():
    field = Field().handle(Paste("x" * 1_000_000 + "tail"))
    assert render_to_string(Input(field), 10, 1).rstrip() == "xxxxx" + "tail"
    home = field.handle(Key("home"))
    assert render_to_string(Input(home), 10, 1) == "x" * 10
