"""Fields: variations of Input and TextArea, a masked Input, a code editor with highlighting and the looks of an
Input (its own box with a label, a line under it, a filled block)."""

from __future__ import annotations

from typing import Any

from .... import Field, Input, Model, Panel, Row, Text, TextArea, fx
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
# (title, multiline?, widget arguments, initial value)
KINDS: tuple[tuple[str, bool, dict[str, Any], str], ...] = (
    ("Input", False, {"placeholder": "type something…"}, ""),
    ("Input(password=True)", False, {"password": True}, "secret"),
    ("TextArea", True, {}, "free text\nwithout line numbers"),
    ("TextArea(line_numbers=True)", True, {"line_numbers": True}, "one\ntwo\nthree"),
    ('TextArea(language="python", line_numbers=True)', True, {"language": "python", "line_numbers": True}, CODE),
)
EDITOR = len(KINDS) - 1
PHONE = "(00) 00000-0000"  # 0 a digit; the rest is typed for you
LOOKS: tuple[InputLook, ...] = ("box", "underline", "filled")  # "plain", the default, is above


class State(Model):
    fields: tuple[Field, ...] = tuple(Field(v, 0 if i == EDITOR else -1, multiline=multi)
                                      for i, (_, multi, _, v) in enumerate(KINDS))
    phone: Field = Field()  # masked: it holds the formatted text; `unmask` gives the digits
    looks: tuple[Field, ...] = tuple(Field() for _ in LOOKS)


def leave(s: State, i: int):
    """esc leaves a TextArea (there tab indents): the focus goes to the next field."""
    return s, fx.focus(f"fields.{(i + 1) % len(KINDS)}")


def view(s: State):
    def panel(i: int, **layout):
        title, multi, kwargs, _ = KINDS[i]
        if multi:
            return Panel(TextArea(s.fields[i], on_cancel=leave, value=i, **kwargs), title=title, **layout)
        return Panel(Input(s.fields[i], **kwargs), title=title, **layout)

    digits = unmask(s.phone.value, PHONE) or "—"
    with Row(gap=1):
        yield panel(0, grow=1)
        yield panel(1, grow=1)
    with Row(gap=1):
        with Panel(title=f'Input(mask="{PHONE}")', grow=1):
            yield Input(s.phone, mask=PHONE, placeholder=PHONE)
        with Panel(title="unmask(text, mask)", grow=1):
            yield Text(f"unmask: {digits}", style="$muted")
    with Row(gap=1):
        yield panel(2, grow=1, height=5)
        yield panel(3, grow=1, height=5)
    yield panel(EDITOR, grow=1)
    with Row(gap=1):
        for i, look in enumerate(LOOKS):
            yield Input(s.looks[i], look=look, label="Shell", placeholder=f'look="{look}"', grow=1)


PAGE = Page("Fields", "Input", "variations of Input and TextArea, a masked input and a code editor", view, '''
Input(m.text, placeholder="type something…")    Input(m.password, password=True)
Input(m.phone, mask="(00) 00000-0000")    unmask(m.phone.value, MASK)  # "11987654321"
TextArea(m.notes, line_numbers=True, on_cancel=leave)  # tab indents, esc: leave
TextArea(m.code, language="python", line_numbers=True)   # editor with highlighting
Input(m.cmd, look="box", label="Shell")    # also look="underline" and look="filled"
''', State())
