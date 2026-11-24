"""Editing: TextArea with undo/redo, selection, search with `Field.find` and copy to the clipboard."""

from __future__ import annotations

from .... import Field, Focus, Help, Input, Model, Panel, Text, TextArea, Update, col, copy, row, toast
from ...page import Ctx, Page

SAMPLE = """Monday: buy apples and bananas.
Tuesday: study Python and Rust.
Wednesday: review the file notes.txt.
Thursday: study Go; Friday: rest."""
KEYS = (("ctrl+z / ctrl+y", "undo / redo"), ("shift+arrows", "select"), ("ctrl+←/→", "word"),
        ("ctrl+a", "all"), ("ctrl+w", "delete word"), ("alt+c", "copy"), ("tab", "search"))


class State(Model):
    focus: Focus = Focus(("text", "search"))
    text: Field = Field(SAMPLE, cursor=0, multiline=True)
    query: Field = Field("study")
    copied: str = ""


def view(s: State, ctx: Ctx):
    sel = s.text.selection
    status = f"selection {sel[0]}–{sel[1]}: {s.text.selected_text!r}" if sel else f"cursor at {s.text.cursor}"
    return col(
        Panel(TextArea(s.text, focused=ctx.focused and s.focus.is_on("text"), line_numbers=True, id="text"),
              title="TextArea", focused=ctx.focused and s.focus.is_on("text")),
        row(Text("find ", style="$muted"),
            Input(s.query, placeholder="text…", focused=ctx.focused and s.focus.is_on("search"), id="search", grow=1),
            Text("  enter: next · shift+enter: previous", style="$muted")),
        Text(status, style="$muted", wrap=False),
        Text(f"copied: {s.copied!r}" if s.copied else "select some text and press alt+c", style="$muted"),
        Help(KEYS),
        gap=1,
    )


update = Update()
update.focus("focus", help="text/search")


@update.key("alt+c", help="copy selection")
def copy_selection(s: State):
    text = s.text.copy()
    if not text:
        return s, toast("nothing selected", "warning")
    return s.set(copied=text), [copy(text), toast(f"{len(text)} characters copied", "success")]


@update.key("enter", "shift+enter", when=lambda s: s.focus.is_on("search"))
def find(s: State, key) -> State:
    return s.set(text=s.text.find(s.query.value, backwards=key.name == "shift+enter"))


update.bind("text", when=lambda s: s.focus.is_on("text"))
update.bind("query", when=lambda s: s.focus.is_on("search"))


PAGE = Page("Editing", "Input", "TextArea with undo, selection, search and copy", view, '''
text: Field = Field("...", multiline=True)     update.bind("text")
m.set(text=m.text.find("study"))              # selects the next match
return m, [copy(m.text.copy()), toast("copied")]
''', State(), update, typing=lambda s: True)
