"""Validation: FormField with error, hint and counter; Input with prefix; Field with filters."""

from __future__ import annotations

import re

from .... import Click, Field, FormField, Input, Key, Model, Text, Update, col, row, set_at
from ...page import Ctx, Page

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
COUNT = 4  # e-mail, postal code, amount, password
POSTAL_DIGITS = 8
MIN_PASSWORD = 8


class State(Model):
    fields: tuple[Field, ...] = (Field("ana@"), Field("", allowed=r"[0-9]", max_length=POSTAL_DIGITS),
                                 Field("", allowed=r"[0-9.]", max_length=10), Field())
    sel: int = 0


def errors(s: State) -> tuple[str | None, ...]:
    email, postal, _amount, password = (f.value for f in s.fields)
    return (
        None if not email or EMAIL.fullmatch(email) else "invalid e-mail",
        None if not postal or len(postal) == POSTAL_DIGITS else f"the postal code has {POSTAL_DIGITS} digits",
        None,
        None if not password or len(password) >= MIN_PASSWORD else f"use at least {MIN_PASSWORD} characters",
    )


def view(s: State, ctx: Ctx):
    errs = errors(s)
    f = s.fields

    def on(i: int) -> bool:
        return ctx.focused and s.sel == i

    fields = (
        FormField("E-mail", Input(f[0], placeholder="you@example.com", focused=on(0)), error=errs[0],
                  hint="used only for notifications", focused=on(0), required=True, id=("vfield", 0), grow=1),
        FormField("Postal code", Input(f[1], placeholder="digits only", focused=on(1)), error=errs[1],
                  counter=(len(f[1].value), POSTAL_DIGITS), focused=on(1), id=("vfield", 1), grow=1),
        FormField("Amount", Input(f[2], prefix="$ ", placeholder="0.00", focused=on(2)),
                  hint="accepts digits and a dot", focused=on(2), id=("vfield", 2), grow=1),
        FormField("Password", Input(f[3], password=True, focused=on(3)), error=errs[3],
                  hint=f"at least {MIN_PASSWORD} characters", focused=on(3), required=True, id=("vfield", 3), grow=1),
    )
    ok = all(e is None for e in errs) and f[0].value and f[3].value
    status = (Text("✓ all good", style="$success") if ok
              else Text("fill in the required fields (*)", style="$muted"))
    return col(row(fields[0], fields[1], gap=2), row(fields[2], fields[3], gap=2), status, gap=1)


update = Update()


@update.key("tab", "down", help="next field")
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


PAGE = Page("Validation", "Input", "FormField with error, hint and counter; Input with prefix and filters", view, '''
postal = Field(allowed=r"[0-9]", max_length=8)       # digits only, up to 8
FormField("Postal code", Input(m.postal), error=err, counter=(len(m.postal.value), 8))
Input(m.amount, prefix="$ ")       Input(m.password, password=True)
''', State(), update, typing=lambda s: True)
