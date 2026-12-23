"""Enter in a multiline Field: the new line starts with the indentation of the current one."""

import pytest

from tuitela import App, Field, Key, Model, Paste, TextArea
from tuitela.testing import Tester
from tuitela.widgets.editor.modal import ModalEditorState, feed

CODE = "async def a():\n    pass"


def entered(text: str, cursor: int, **changes) -> Field:
    return Field(text, multiline=True).set(cursor=cursor, **changes).handle(Key("enter"))


@pytest.mark.parametrize(("text", "cursor", "want"), [
    (CODE, len(CODE), CODE + "\n    "),
    ("\tx", 2, "\tx\n\t"),
    ("  \tx", 4, "  \tx\n  \t"),
    ("    pass", 6, "    pa\n    ss"),  # the rest of the line goes down with the indentation
    ("    pass", 0, "\n    pass"),  # before the indentation: nothing to repeat
    ("    pass", 2, "  \n    pass"),  # inside it: only what is before the cursor
    ("    ", 4, "    \n    "),
    ("a  b", 4, "a  b\n"),  # spaces after the text are not indentation
    ("    a\nb", 7, "    a\nb\n"),  # the line of the cursor counts, not the one above
])
def test_enter_repeats_the_indentation_before_the_cursor(text, cursor, want):
    field = entered(text, cursor)
    assert field.value == want
    assert field.cursor == len(want) - len(text[cursor:])


def test_a_selection_gives_the_indentation_of_the_line_where_it_starts():
    text = "    one\n        two"
    assert entered(text, len(text), anchor=5).value == "    o\n    "


def test_one_undo_takes_back_the_line_and_its_indentation():
    field = entered(CODE, len(CODE))
    assert field.undo().value == CODE
    assert field.undo().redo().value == CODE + "\n    "


def test_the_indentation_counts_in_max_length():
    field = Field("  a", multiline=True, max_length=5).set(cursor=3)
    assert field.handle(Key("enter")).value == "  a"
    assert field.set(max_length=6).handle(Key("enter")).value == "  a\n  "


def test_pasted_lines_stay_as_they_are():
    class Notes(Model):
        text: Field = Field(CODE, multiline=True)

    t = Tester(App(Notes(), lambda m: TextArea(m.text, language="python")), (40, 8))
    t.paste("\nx\n  y")
    assert t.model.text.value == CODE + "\nx\n  y"
    t.press("enter")
    assert t.model.text.value.endswith("\n  y\n  ")


def test_the_modal_editor_repeats_it_in_insert_mode_and_undoes_it_at_once():
    s = feed(ModalEditorState().load("    pass"), "A<enter>x<esc>")
    assert s.text == "    pass\n    x"
    assert feed(s, "u").text == "    pass"


@pytest.mark.parametrize("line", ["", "    x"])  # also in a line with its own indentation
def test_a_macro_types_a_paste_as_it_was(line):
    pasted = "if x:\n    y\n    z\n"
    recorded = feed(feed(ModalEditorState().load(line), "$qqi").handle(Paste(pasted)), "<esc>q")
    assert recorded.text == line[:-1] + pasted + line[-1:]
    assert feed(recorded.load(line), "$@q").text == recorded.text


def test_a_line_pasted_in_the_modal_editor_stays_as_it_is():
    s = feed(ModalEditorState().load("    pass"), "A").handle(Paste("\nx"))
    assert s.text == "    pass\nx"
