"""Form: Input, TextArea, Switch, Select, Checkbox and Button; tab walks them in the order they are drawn."""

from __future__ import annotations

from .... import (
    Box,
    Button,
    Checkbox,
    Col,
    Field,
    Input,
    Model,
    Panel,
    Row,
    Select,
    SelectState,
    Switch,
    Text,
    TextArea,
    fx,
)
from ...page import Page

MODES = ("automatic", "manual", "off")
SURFACE = "on $surface"


class State(Model):
    name: Field = Field()
    notes: Field = Field(multiline=True)
    active: bool = True
    mode: SelectState = SelectState(options=MODES)
    agree: bool = False


def set_active(s: State, on: bool) -> State:
    return s.set(active=on)


def set_agree(s: State, checked: bool) -> State:
    return s.set(agree=checked)


def leave_notes(s: State):
    """esc leaves the notes (tab indents there)."""
    return s, fx.focus("active")


def save(s: State):
    if not s.name.value.strip():
        return s, [fx.focus("name"), fx.toast("fill in the name", "error", "Form")]
    if not s.agree:
        return s, [fx.focus("save"), fx.toast("accept the terms", "warning", "Form")]
    return s, fx.toast(f"{s.name.value} saved ({s.mode.value})", "success", "Form")


def line(label: str, widget, height: int = 1):
    return Row(Text(label, style="$muted", width=10), widget, height=height)


def view(s: State):
    with Panel(title="Form", padding=(1, 2), grow=1), Col(gap=1):
        yield line("Name", Box(Input(s.name, placeholder="your name", on_submit=save), style=SURFACE, padding=(0, 1),
                               grow=1))
        yield line("Notes", Box(TextArea(s.notes, placeholder="write something… (esc leaves)", on_cancel=leave_notes),
                                style=SURFACE, padding=(0, 1), grow=1), height=4)
        yield line("Active", Switch(s.active, "get notifications", on_change=set_active, key="active"))
        yield line("Mode", Select(s.mode, width=20))
        yield line("", Checkbox(s.agree, "I accept the terms", on_change=set_agree))
        yield line("", Button("Save", variant="primary", on_click=save, key="save", width=12))


PAGE = Page("Form", "Input", "Input, TextArea, Switch, Select, Checkbox and Button", view, '''
Input(m.name, placeholder="your name", on_submit=save)    # save(m, text)
Switch(m.active, "notifications", on_change=set_active)   # plain values: a callback
Select(m.mode)        Checkbox(m.agree, "I accept", on_change=set_agree)
Button("Save", variant="primary", on_click=save)  # return m, fx.toast("saved")
''', State())
