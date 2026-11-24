"""Fields: variations of Input and TextArea, including a code editor with highlighting."""

from __future__ import annotations

from typing import Any

from .... import Click, Field, Input, Key, Model, Panel, TextArea, Update, col, row, set_at
from ...page import Ctx, Page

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


class State(Model):
    fields: tuple[Field, ...] = tuple(Field(v, 0 if i == EDITOR else -1, multiline=multi)
                                      for i, (_, multi, _, v) in enumerate(KINDS))
    sel: int = 0


def view(s: State, ctx: Ctx):
    def panel(i: int, **layout):
        title, multi, kwargs, _ = KINDS[i]
        on = ctx.focused and s.sel == i
        return Panel((TextArea if multi else Input)(s.fields[i], focused=on, **kwargs), title=title, focused=on,
                     id=("field", i), **layout)

    return col(
        row(panel(0, grow=1), panel(1, grow=1), gap=1),
        row(panel(2, grow=1, height=5), panel(3, grow=1, height=5), gap=1),
        panel(EDITOR, grow=1),
        grow=1,
    )


update = Update()


@update.key("tab", help="next field")
def next_field(s: State) -> State:
    return s.set(sel=(s.sel + 1) % len(KINDS))


@update.key("shift+tab")
def prev_field(s: State) -> State:
    return s.set(sel=(s.sel - 1) % len(KINDS))


@update.on(Key)
def type_key(s: State, key: Key):
    f = s.fields[s.sel]
    return s.set(fields=set_at(s.fields, s.sel, f.handle(key))) if f.handles(key) else None


@update.on(Click, target=("field", int))
def click(s: State, msg: Click) -> State:
    return s.set(sel=msg.target[1])


PAGE = Page("Fields", "Input", "variations of Input and TextArea, with a code editor", view, '''
Input(m.text, placeholder="type something…")    Input(m.password, password=True)
TextArea(m.notes)                               TextArea(m.notes, line_numbers=True)
TextArea(m.code, language="python", line_numbers=True)     # editor with highlighting
''', State(), update, typing=lambda s: True)
