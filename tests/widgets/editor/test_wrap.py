"""ModalEditor(wrap=True): long lines soft-wrap; the cursor, clicks, matches and selections follow the rows."""

from tuitela import App, Model
from tuitela.core.keys import Click
from tuitela.core.state import lines_of
from tuitela.render.node import render, render_to_string
from tuitela.testing import Tester
from tuitela.widgets.editor.modal import HERE, ModalEditorState, feed
from tuitela.widgets.editor.view import ModalEditor
from tuitela.widgets.input.wrap import wrap_top

LONG = "alpha beta gamma delta"
TEXT = LONG + "\nshort\n" + "\n".join(f"l{i}" for i in range(20))
W, H = 14, 6  # 3 gutter columns: the text gets 11


def state(text: str = TEXT) -> ModalEditorState:
    return ModalEditorState().load(text)


def test_long_lines_wrap_at_a_space_and_next_rows_have_no_number():
    rows = render_to_string(ModalEditor(state(), wrap=True), W, H).split("\n")
    assert [r.rstrip() for r in rows[:5]] == [" 1 alpha", "   beta", "   gamma", "   delta", " 2 short"]
    plain = render_to_string(ModalEditor(state()), W, H).split("\n")
    assert plain[1].startswith(" 2 short")  # off: one row per line, cut at the edge


def test_a_word_longer_than_the_row_breaks_inside():
    rows = render_to_string(ModalEditor(state("x" * 25), wrap=True, line_numbers=False), 12, 4).split("\n")
    assert rows[:3] == ["x" * 11, "x" * 11, "xxx"]


def test_the_cursor_is_on_its_row():
    s = feed(state(), "fd")  # the "d" of delta, on the 4th row
    assert s.position == (0, 17)
    assert render(ModalEditor(s, wrap=True), W, H).cursor == (3, 3, "block")
    assert render(ModalEditor(feed(s, "j"), wrap=True), W, H).cursor == (7, 4, "block")  # j moves by line


def test_the_view_follows_the_cursor_row_and_keeps_whole_lines_at_the_top():
    assert wrap_top(lines_of(TEXT), 0, 4, 0, 11, 5) == 1  # rows of lines 0..4 are 4+1+1+1+1: line 0 leaves
    rows = render_to_string(ModalEditor(feed(state(), "4j"), wrap=True), W, H).split("\n")
    assert rows[0].startswith(" 2 short") and rows[3].startswith(" 5 l2")
    tall = "word " * 30
    end = render(ModalEditor(feed(state(tall), "$"), wrap=True, line_numbers=False), 12, 4)
    assert end.cursor is not None and end.cursor[1] == 2  # a tall line scrolls inside the view


def test_search_matches_and_visual_spans_are_painted_on_the_wrapped_rows():
    s = feed(state(), "/delta<enter>0")
    buf = render(ModalEditor(s, wrap=True), W, H)
    row = 3 * buf.w
    assert buf.styles[row + 3] != buf.styles[row + 2]  # "delta" on the 4th row is marked, the gutter is not
    plain = render(ModalEditor(feed(s, ":noh<enter>"), wrap=True), W, H)
    assert plain.styles[row + 3] == plain.styles[row + 2]
    visual = render(ModalEditor(feed(state(), "fgvfd"), wrap=True), W, H)
    assert visual.styles[2 * buf.w + 4] != visual.styles[2 * buf.w + 2]  # "gamma" (3rd row) selected
    block = render(ModalEditor(feed(state("ab cd ef gh ij kl mn\nab cd ef gh ij kl mn"), "fk<c-v>jl"), wrap=True,
                               line_numbers=False), 12, 6)
    w = block.w  # rows "ab cd ef " and "gh ij kl mn": "kl" is at x 6 on each line's 2nd row
    assert block.styles[w + 6] == block.styles[3 * w + 6] != block.styles[w + 4]
    assert block.styles[6] == block.styles[w + 4]  # the first rows are outside the block


class Notes(Model):
    editor: ModalEditorState = state()


def view(m: Notes):
    return ModalEditor(m.editor, wrap=True, grow=1)


def test_clicks_map_rows_to_columns_and_keys_keep_the_view_on_the_cursor():
    t = Tester(App(Notes(), view), (W, H))
    rows = [(target, rect) for target, rect in t.app._last.regions if isinstance(target, tuple) and target[0] is HERE]
    target, rect = rows[2]  # "gamma"
    assert target[1] == 0
    t.send(Click(rect.x + 4, rect.y, target=target))
    assert t.model.editor.position == (0, 12)
    t.send(Click(rect.x + 12, rect.y, target=target))  # past the row's end: the row's last column
    assert t.model.editor.position == (0, 16)
    t.send(Click(rect.x, rect.y, target=target))  # on the gutter: the row's first column
    assert t.model.editor.position == (0, 11)
    t.press("4", "j")
    assert t.model.editor.top == 1 and t.screen().startswith(" 2 short")
    t.press("k")
    assert t.screen().startswith(" 2 short")  # moving up inside the view does not scroll it
