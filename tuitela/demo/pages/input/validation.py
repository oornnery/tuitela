"""Validation: FormField with error, hint and counter; Input with prefix; Field with filters."""

from __future__ import annotations

import re

from .... import Col, Field, FormField, Input, Model, Row, Text
from ...page import Page

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
POSTAL_DIGITS = 8
MIN_PASSWORD = 8


class State(Model):
    fields: tuple[Field, ...] = (Field("ana@"), Field("", allowed=r"[0-9]", max_length=POSTAL_DIGITS),
                                 Field("", allowed=r"[0-9.]", max_length=10), Field())


def errors(s: State) -> tuple[str | None, ...]:
    email, postal, _amount, password = (f.value for f in s.fields)
    return (
        None if not email or EMAIL.fullmatch(email) else "invalid e-mail",
        None if not postal or len(postal) == POSTAL_DIGITS else f"the postal code has {POSTAL_DIGITS} digits",
        None,
        None if not password or len(password) >= MIN_PASSWORD else f"use at least {MIN_PASSWORD} characters",
    )


def view(s: State):
    errs = errors(s)
    f = s.fields
    ok = all(e is None for e in errs) and f[0].value and f[3].value
    with Col(gap=1):
        with Row(gap=2):
            yield FormField("E-mail", Input(f[0], placeholder="you@example.com"), error=errs[0],
                            hint="used only for notifications", required=True, grow=1)
            yield FormField("Postal code", Input(f[1], placeholder="digits only"), error=errs[1],
                            counter=(len(f[1].value), POSTAL_DIGITS), grow=1)
        with Row(gap=2):
            yield FormField("Amount", Input(f[2], prefix="$ ", suffix=" USD", placeholder="0.00"),
                            hint="accepts digits and a dot", grow=1)
            yield FormField("Password", Input(f[3], password=True), error=errs[3],
                            hint=f"at least {MIN_PASSWORD} characters", required=True, grow=1)
        if ok:
            yield Text("✓ all good", style="$success")
        else:
            yield Text("fill in the required fields (*)", style="$muted")


PAGE = Page("Validation", "Input", "FormField with error, hint and counter; Input with prefix and filters", view, '''
postal = Field(allowed=r"[0-9]", max_length=8)       # digits only, up to 8
FormField("Postal code", Input(m.postal), error=err, counter=(len(m.postal.value), 8))
Input(m.amount, prefix="$ ", suffix=" USD")       Input(m.password, password=True)
''', State())
