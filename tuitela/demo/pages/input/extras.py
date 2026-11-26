"""Input extras: a Calendar drawn for a fixed month and one without arrows, a TextArea that wraps, Tags and a
Select that tell the page what changed, and a ModalEditor with no line numbers and no status line, wrapping its
lines."""

from __future__ import annotations

from datetime import date

from .... import (
    Calendar,
    CalendarState,
    Col,
    Field,
    ModalEditor,
    ModalEditorState,
    Model,
    Panel,
    Row,
    Select,
    SelectState,
    Tags,
    TagsState,
    Text,
    TextArea,
)
from ...page import Page

TODAY = date(2026, 1, 8)  # a fixed day: the page looks the same on any date
DUE = date(2026, 1, 15)
NOTES = "A TextArea with wrap=True breaks a long line at the last space that fits, so nothing scrolls sideways."
PROSE = ("A long line in the modal editor: with wrap=True it continues on the next row, and this is the end of it.\n"
         "j and k still move by whole lines.\n")
EDITOR_ROWS = 4
NOTES_ROWS = 5
SELECT_WIDTH = 30


class State(Model):
    day: CalendarState = CalendarState(DUE)
    notes: Field = Field(NOTES, cursor=0, multiline=True)
    tags: TagsState = TagsState(tags=("python", "tui"))
    mode: SelectState = SelectState(options=("auto", "manual", "off"))
    editor: ModalEditorState = ModalEditorState(rows=EDITOR_ROWS).load(PROSE)
    last: str = "nothing changed yet"


def notes_changed(s: State, text: str) -> State:
    return s.set(last=f"TextArea on_change: {len(text)} characters")


def tags_changed(s: State, tags: tuple[str, ...]) -> State:
    return s.set(last=f"Tags on_change: {', '.join(tags)}")


def mode_changed(s: State, option: str) -> State:
    return s.set(last=f"Select on_change: {option}")


def calendars(s: State):
    # two on purpose: one is a month drawn only, the other a CalendarState that takes the keys
    with Panel(title="Calendar(2026, 1)", subtitle="selected=, today="):
        yield Calendar(DUE.year, DUE.month, selected=DUE.day, today=TODAY)
    with Panel(title="Calendar(m.day)", subtitle="nav=False"):
        yield Calendar(s.day, nav=False, today=TODAY)


def view(s: State):
    with Col(gap=1):
        with Row(gap=1):
            yield from calendars(s)
            with Panel(title="TextArea", subtitle="wrap=True, on_change=", grow=1):
                yield TextArea(s.notes, wrap=True, on_change=notes_changed, height=NOTES_ROWS)
        with Row(gap=1):
            with Panel(title="Tags", subtitle="placeholder=, on_change=", grow=1):
                yield Tags(s.tags, placeholder="add a label…", on_change=tags_changed)
            with Panel(title="Select", subtitle="on_change=", width=SELECT_WIDTH):
                yield Select(s.mode, on_change=mode_changed)
        with Panel(title="ModalEditor", subtitle="line_numbers=False, status=False, wrap=True"):
            yield ModalEditor(s.editor, line_numbers=False, status=False, wrap=True, height=EDITOR_ROWS)
        yield Text(s.last, style="$muted")


PAGE = Page("Input extras", "Input", "a fixed Calendar, a wrapping TextArea, on_change of Tags and Select, a bare "
            "ModalEditor", view, '''
Calendar(2026, 1, selected=15, today=date(2026, 1, 8))    # a fixed month, drawn only
Calendar(m.day, nav=False)               # a CalendarState, without the « ‹ › » arrows
TextArea(m.notes, wrap=True, on_change=changed)          # changed(m, text)
Tags(m.tags, placeholder="add a label…", on_change=tagged)       # tagged(m, tags)
Select(m.mode, on_change=mode_changed)                   # mode_changed(m, option)
ModalEditor(m.editor, line_numbers=False, status=False, wrap=True)
''', State())
