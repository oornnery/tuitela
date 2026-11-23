"""Validação: FormField com erro, dica e contador; Input com prefixo; Field com filtros."""

from __future__ import annotations

import re

from ... import Click, Field, FormField, Input, Key, Model, Text, Update, col, row, set_at
from ..page import Ctx, Page

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
COUNT = 4  # e-mail, CEP, valor, senha
CEP_DIGITS = 8
MIN_PASSWORD = 8


class State(Model):
    fields: tuple[Field, ...] = (Field("ana@"), Field("", allowed=r"[0-9]", max_length=CEP_DIGITS),
                                 Field("", allowed=r"[0-9,]", max_length=10), Field())
    sel: int = 0


def errors(s: State) -> tuple[str | None, ...]:
    email, cep, _valor, senha = (f.value for f in s.fields)
    return (
        None if not email or EMAIL.fullmatch(email) else "e-mail inválido",
        None if not cep or len(cep) == CEP_DIGITS else f"o CEP tem {CEP_DIGITS} números",
        None,
        None if not senha or len(senha) >= MIN_PASSWORD else f"use pelo menos {MIN_PASSWORD} caracteres",
    )


def view(s: State, ctx: Ctx):
    errs = errors(s)
    f = s.fields

    def on(i: int) -> bool:
        return ctx.focused and s.sel == i

    fields = (
        FormField("E-mail", Input(f[0], placeholder="voce@exemplo.com", focused=on(0)), error=errs[0],
                  hint="usamos só para avisos", focused=on(0), required=True, id=("vfield", 0), grow=1),
        FormField("CEP", Input(f[1], placeholder="só números", focused=on(1)), error=errs[1],
                  counter=(len(f[1].value), CEP_DIGITS), focused=on(1), id=("vfield", 1), grow=1),
        FormField("Valor", Input(f[2], prefix="R$ ", placeholder="0,00", focused=on(2)),
                  hint="aceita números e vírgula", focused=on(2), id=("vfield", 2), grow=1),
        FormField("Senha", Input(f[3], password=True, focused=on(3)), error=errs[3],
                  hint=f"mínimo de {MIN_PASSWORD} caracteres", focused=on(3), required=True, id=("vfield", 3), grow=1),
    )
    ok = all(e is None for e in errs) and f[0].value and f[3].value
    status = (Text("✓ tudo certo", style="$success") if ok
              else Text("preencha os campos obrigatórios (*)", style="$muted"))
    return col(row(fields[0], fields[1], gap=2), row(fields[2], fields[3], gap=2), status, gap=1)


update = Update()


@update.key("tab", "down", help="próximo campo")
def next_field(s: State) -> State:
    return s.set(sel=(s.sel + 1) % COUNT)


@update.key("shift+tab", "up")
def prev_field(s: State) -> State:
    return s.set(sel=(s.sel - 1) % COUNT)


@update.on(Key)
def type_key(s: State, key: Key):
    f = s.fields[s.sel]
    return s.set(fields=set_at(s.fields, s.sel, f.handle(key))) if f.handles(key) else None


@update.on(Click, target=("vfield", int))
def click(s: State, msg: Click) -> State:
    return s.set(sel=msg.target[1])


PAGE = Page("Validação", "Entrada", "FormField com erro, dica e contador; Input com prefixo e filtros", view, '''
cep = Field(allowed=r"[0-9]", max_length=8)          # só números, até 8
FormField("CEP", Input(m.cep), error=erro, counter=(len(m.cep.value), 8))
Input(m.valor, prefix="R$ ")       Input(m.senha, password=True)
''', State(), update, typing=lambda s: True)
