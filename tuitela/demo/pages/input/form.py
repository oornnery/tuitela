"""Form: Input, TextArea, Switch, Select, Checkbox and Button with tab focus."""

from __future__ import annotations

from .... import (
    Box,
    Button,
    Checkbox,
    Click,
    Field,
    Input,
    Key,
    Model,
    Panel,
    Select,
    SelectState,
    Switch,
    Text,
    TextArea,
    Update,
    col,
    row,
    toast,
)
from ....core.focus import Focus
from ....core.update import UNHANDLED
from ...page import Ctx, Page

FIELDS = ("name", "notes", "active", "mode", "terms", "save")
TEXT_FIELDS = ("name", "notes")
MODES = ("automatic", "manual", "off")


class State(Model):
    focus: Focus = Focus(FIELDS)
    name: Field = Field()
    notes: Field = Field(multiline=True)
    active: bool = True
    mode: SelectState = SelectState(options=MODES, id="mode")
    agree: bool = False


def line(label: str, widget, height: int = 1):
    if not isinstance(widget, Box):
        widget = Box(widget, padding=(0, 0, 0, 1))
    return row(Text(label, style="$muted", width=10), widget, height=height)


def view(s: State, ctx: Ctx):
    f = s.focus.current if ctx.focused else None
    surface = "on $surface"
    return Panel(
        col(
            line("Name", Box(Input(s.name, placeholder="your name", focused=f == "name"), style=surface,
                             padding=(0, 1), grow=1, id="name")),
            line("Notes", Box(TextArea(s.notes, placeholder="write something…", focused=f == "notes"), style=surface,
                              padding=(0, 1), grow=1, id="notes"), height=4),
            line("Active", Switch(s.active, "get notifications", focused=f == "active", id="active")),
            line("Mode", Select(s.mode, focused=f == "mode", width=20)),
            line("", Checkbox("I accept the terms", s.agree, focused=f == "terms", id="terms")),
            line("", Button("Save", variant="primary", focused=f == "save", width=12, id="save")),
            gap=1,
        ),
        title="Form",
        focused=ctx.focused,
        padding=(1, 2),
        grow=1,
    )


update = Update()


def on(name: str):
    return lambda s: s.focus.is_on(name)


def not_typing(s: State) -> bool:
    return s.focus.current not in TEXT_FIELDS and not s.mode.open


def save(s: State):
    if not s.name.value.strip():
        return s.set(focus=s.focus.to("name")), toast("fill in the name", "error", "Form")
    if not s.agree:
        return s.set(focus=s.focus.to("terms")), toast("accept the terms", "warning", "Form")
    return s, toast(f"{s.name.value} saved ({s.mode.value})", "success", "Form")


@update.on(Click)
def select_clicks(s: State, msg: Click):
    """The select handles clicks on itself and, while open, anywhere: a click outside closes it and still
    reaches what was clicked."""
    if not s.mode.handles(msg):
        return None
    mine = msg.target == s.mode.id or (isinstance(msg.target, tuple) and msg.target[0] == s.mode.id)
    if mine:
        return s.set(mode=s.mode.handle(msg), focus=s.focus.to("mode"))
    closed = s.set(mode=s.mode.handle(msg))
    result = update.dispatch(closed, msg)
    return closed if result is UNHANDLED else result


@update.on(Click, target=lambda t: t in FIELDS)
def click_field(s: State, msg: Click):
    s = s.set(focus=s.focus.to(msg.target))
    return activate(s) if msg.target not in TEXT_FIELDS else s


# while the dropdown is open the select owns the keys: arrows move inside it instead of changing field
update.bind("mode", when=lambda s: s.mode.open)


# tab/shift+tab and clicks on the ids; the clicks above come first because they also activate the field
update.focus("focus", help="next field", when=lambda s: not s.mode.open)


def next_field(s: State) -> State:
    return s.set(focus=s.focus.next())


def prev_field(s: State) -> State:
    return s.set(focus=s.focus.prev())


@update.on(Key, when=on("name"))
def type_name(s: State, key: Key):
    if key.name in ("down", "enter"):
        return next_field(s)
    if key.name == "up":
        return prev_field(s)
    return s.set(name=s.name.handle(key)) if s.name.handles(key) else None


@update.on(Key, when=on("notes"))
def type_notes(s: State, key: Key):
    return s.set(notes=s.notes.handle(key)) if s.notes.handles(key) else None


@update.key("down", "j", when=not_typing)
def down(s: State) -> State:
    return next_field(s)


@update.key("up", "k", when=not_typing)
def up(s: State) -> State:
    return prev_field(s)


@update.key("enter", " ", help="activate", when=not_typing)
def activate(s: State):
    match s.focus.current:
        case "active":
            return s.set(active=not s.active)
        case "terms":
            return s.set(agree=not s.agree)
        case "mode":
            return s.set(mode=s.mode.handle(Key("enter")))
    return save(s)


PAGE = Page("Form", "Input", "Input, TextArea, Switch, Select, Checkbox and Button", view, '''
name: Field = Field()                          # in the model
m.set(name=m.name.handle(key))                 # in update
Input(m.name, placeholder="your name")         # in the view
return m, toast("saved", "success")            # the App shows it and it fades out
''', State(), update, typing=lambda s: s.focus.current in TEXT_FIELDS)
