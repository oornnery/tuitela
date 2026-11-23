"""Campos: variações de Input e TextArea, incluindo um editor de código com destaque."""

from __future__ import annotations

from typing import Any

from ... import Click, Field, Input, Key, Model, Panel, TextArea, Update, col, row, set_at
from ..page import Ctx, Page

CODE = '''from dataclasses import dataclass


@dataclass
class Ponto:
    x: float = 0.0
    y: float = 0.0

    def distancia(self, outro: "Ponto") -> float:
        # teorema de Pitágoras
        return ((self.x - outro.x) ** 2 + (self.y - outro.y) ** 2) ** 0.5
'''
# (título, várias linhas?, argumentos do widget, valor inicial)
KINDS: tuple[tuple[str, bool, dict[str, Any], str], ...] = (
    ("Input", False, {"placeholder": "digite algo…"}, ""),
    ("Input(password=True)", False, {"password": True}, "segredo"),
    ("TextArea", True, {}, "texto livre\nsem números de linha"),
    ("TextArea(line_numbers=True)", True, {"line_numbers": True}, "uma\nduas\ntrês"),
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


@update.key("tab", help="próximo campo")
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


PAGE = Page("Campos", "Entrada", "variações de Input e TextArea, com editor de código", view, '''
Input(m.texto, placeholder="digite algo…")      Input(m.senha, password=True)
TextArea(m.notas)                               TextArea(m.notas, line_numbers=True)
TextArea(m.codigo, language="python", line_numbers=True)   # editor com destaque
''', State(), update, typing=lambda s: True)
