"""Editing: TextArea with undo/redo, selection, search with `Field.find` and copy to the clipboard."""

from __future__ import annotations

from .... import Col, Field, Help, Input, Model, Panel, Row, Text, TextArea, Update, fx
from ...page import Page

SAMPLE = """Monday: buy apples and bananas.
Tuesday: study Python and Rust.
Wednesday: review the file notes.txt.
Thursday: study Go; Friday: rest."""
KEYS = (("ctrl+z / ctrl+y", "undo / redo"), ("shift+arrows", "select"), ("ctrl+←/→", "word"),
        ("ctrl+a", "all"), ("ctrl+w", "delete word"), ("alt+c", "copy"), ("esc", "search"))


class State(Model):
    text: Field = Field(SAMPLE, cursor=0, multiline=True)
    query: Field = Field("study")
    copied: str = ""


def view(s: State):
    sel = s.text.selection
    status = f"selection {sel[0]}–{sel[1]}: {s.text.selected_text!r}" if sel else f"cursor at {s.text.cursor}"
    with Col(gap=1):
        with Panel(title="TextArea (esc: search)"):
            yield TextArea(s.text, line_numbers=True, on_cancel=to_search)
        with Row():
            yield Text("find ", style="$muted")
            yield Input(s.query, placeholder="text…", on_submit=find_next, grow=1)
            yield Text("  enter: next · shift+enter: previous", style="$muted")
        yield Text(status, style="$muted", wrap=False)
        yield Text(f"copied: {s.copied!r}" if s.copied else "select some text and press alt+c", style="$muted")
        yield Help(KEYS)


def to_search(s: State):
    return s, fx.focus("query")


def find_next(s: State) -> State:
    return s.set(text=s.text.find(s.query.value))


update = Update()


@update.key("shift+enter", help="previous match")
def find_previous(s: State) -> State:
    return s.set(text=s.text.find(s.query.value, backwards=True))


@update.key("alt+c", help="copy selection")
def copy_selection(s: State):
    text = s.text.copy()
    if not text:
        return s, fx.toast("nothing selected", "warning")
    return s.set(copied=text), [fx.copy(text), fx.toast(f"{len(text)} characters copied", "success")]


PAGE = Page("Editing", "Input", "TextArea with undo, selection, search and copy", view, '''
TextArea(m.text, line_numbers=True)    # undo, selection, words: all in the Field
Input(m.query, on_submit=find_next)
m.set(text=m.text.find(m.query.value))       # selects the next match
return m, [fx.copy(m.text.copy()), fx.toast("copied")]
''', State(), update)
