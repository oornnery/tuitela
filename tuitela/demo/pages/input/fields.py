"""Fields: variations of Input and TextArea, a masked Input, a code editor with highlighting, a TextArea whose line
numbers f3 switches and one Input whose look f2 switches (plain, its own box with a label, a line under it, a
filled block). In a TextArea tab indents and shift+tab leaves it. The page keys are function keys: letters go
into the focused field."""

from __future__ import annotations

from typing import Any, get_args

from .... import Col, Field, Input, Model, Panel, Row, Text, TextArea, Update, fx
from ....render.options import InputLook
from ....widgets.input.mask import unmask
from ...page import Page

CODE = '''from dataclasses import dataclass


@dataclass
class Point:
    x: float = 0.0
    y: float = 0.0

    def distance(self, other: "Point") -> float:
        # Pythagorean theorem
        return ((self.x - other.x) ** 2 + (self.y - other.y) ** 2) ** 0.5
'''
# (title, multiline?, widget arguments, initial value); the TextArea's line_numbers come from the model
KINDS: tuple[tuple[str, bool, dict[str, Any], str], ...] = (
    ("Input", False, {"placeholder": "type something…"}, ""),
    ("Input(password=True)", False, {"password": True}, "secret"),
    ("TextArea", True, {}, "free text\nwith or without\nline numbers"),
    ('TextArea(language="python", line_numbers=True)', True, {"language": "python", "line_numbers": True}, CODE),
)
NOTES = 2
EDITOR = len(KINDS) - 1
PHONE = "(00) 00000-0000"  # 0 a digit; the rest is typed for you
LOOKS: tuple[InputLook, ...] = get_args(InputLook)
NOTES_ROWS = 5


class State(Model):
    fields: tuple[Field, ...] = tuple(Field(v, 0 if i == EDITOR else -1, multiline=multi)
                                      for i, (_, multi, _, v) in enumerate(KINDS))
    phone: Field = Field()  # masked: it holds the formatted text; `unmask` gives the digits
    shell: Field = Field()
    look: InputLook = "box"
    numbers: bool = False  # the line numbers of the TextArea


update = Update()


@update.key("f2", help="input look")
def next_look(s: State) -> State:
    return s.set(look=LOOKS[(LOOKS.index(s.look) + 1) % len(LOOKS)])


@update.key("f3", help="line numbers")
def toggle_numbers(s: State) -> State:
    return s.set(numbers=not s.numbers)


def leave(s: State, i: int):
    """esc leaves a TextArea (there tab indents): the focus goes to the next field."""
    return s, fx.focus(f"fields.{(i + 1) % len(KINDS)}")


def panel(s: State, i: int, **layout) -> Panel:
    title, multi, kwargs, _ = KINDS[i]
    if not multi:
        return Panel(Input(s.fields[i], **kwargs), title=title, **layout)
    if i == NOTES:
        title = f"TextArea(line_numbers={s.numbers})  (f3: next)"
        return Panel(TextArea(s.fields[i], on_cancel=leave, value=i, line_numbers=s.numbers), title=title, **layout)
    return Panel(TextArea(s.fields[i], on_cancel=leave, value=i, **kwargs), title=title, **layout)


def view(s: State):
    digits = unmask(s.phone.value, PHONE) or "—"
    with Row(gap=1):
        yield panel(s, 0, grow=1)
        yield panel(s, 1, grow=1)
    with Row(gap=1):
        with Panel(title=f'Input(mask="{PHONE}")', grow=1):
            yield Input(s.phone, mask=PHONE, placeholder=PHONE)
        with Panel(title="unmask(text, mask)", grow=1):
            yield Text(f"unmask: {digits}", style="$muted")
    with Row(gap=1):
        yield panel(s, NOTES, grow=1, height=NOTES_ROWS)
        with Col(grow=1, height=NOTES_ROWS):  # no panel around it: the looks draw their own frame
            yield Text(f'Input(look="{s.look}", label="Shell")  (f2: next)', style="$muted")
            yield Input(s.shell, look=s.look, label="Shell", placeholder="a command", key="shell")
    yield panel(s, EDITOR, grow=1)


PAGE = Page("Fields", "Input", "variations of Input and TextArea, a masked input and a code editor", view, '''
Input(m.text, placeholder="type something…")    Input(m.password, password=True)
Input(m.phone, mask="(00) 00000-0000")    unmask(m.phone.value, MASK)  # "11987654321"
TextArea(m.notes, line_numbers=True, on_cancel=leave)  # tab indents, ⇧tab/esc: leave
TextArea(m.code, language="python", line_numbers=True)   # editor with highlighting
Input(m.cmd, look="box", label="Shell")    # "plain" (default), "underline", "filled"
''', State(), update)
