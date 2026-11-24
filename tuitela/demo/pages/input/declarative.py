"""Forms extra: a declarative Form with validation and submit; AstView next to the code it reads."""

from __future__ import annotations

import re

from .... import Code, Model, Panel, Text, TreeNode, col, row, toast
from ....widgets.data.ast import AstView
from ....widgets.input.form import Form, FormItem, FormState
from ...page import Ctx, Page

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MIN_NAME = 2
SAMPLE = '''def greet(name, times=2):
    for _ in range(times):
        print("hi", name)

greet("ada")'''


def check_email(value: str) -> str | None:
    return None if EMAIL.fullmatch(value) else "invalid e-mail"


def check_name(value: str) -> str | None:
    return None if len(value.strip()) >= MIN_NAME else f"at least {MIN_NAME} letters"


FORM = FormState((
    FormItem("name", "Name", required=True, validate=check_name, placeholder="your name", max_length=30),
    FormItem("email", "E-mail", required=True, validate=check_email, placeholder="you@example.com"),
    FormItem("plan", "Plan", "choice", options=("free", "pro")),
    FormItem("terms", "I accept the terms", "check", required=True),
), submit="Sign up")


class State(Model):
    form: FormState = FORM
    sent: str = ""
    lines: tuple[int, int] | None = None  # (first, last) line of the marked syntax node


def send(s: State, values: dict):
    sent = ", ".join(f"{k}={v}" for k, v in values.items())
    return s.set(form=s.form.reset(), sent=sent), toast(f"welcome, {values['name']}", "success", "Form")


def show_lines(s: State, node: TreeNode) -> State:
    return s.set(lines=node.data)


def view(s: State, ctx: Ctx):
    lines = set(range(s.lines[0], s.lines[1] + 1)) if s.lines else set()
    sent = Text(f"sent: {s.sent}" if s.sent else "fill in and press enter on the button", style="$muted")
    return row(
        Panel(col(Form(s.form, on_submit=send), sent, gap=1), title="Form", grow=1),
        col(
            Panel(AstView(SAMPLE, on_select=show_lines), title="AstView", grow=1),
            Panel(Code(SAMPLE, highlight_lines=lines), title="code"),
            Text("↑/↓ move · enter marks the lines · →/← open and close", style="$muted"),
            grow=1,
        ),
        gap=1,
    )


PAGE = Page("Forms extra", "Input", "Declarative Form with validation; AstView with the selected lines", view, '''
form = FormState((FormItem("email", "E-mail", required=True, validate=check),
                  FormItem("terms", "I accept", "check", required=True)))
Form(m.form, on_submit=send)              # send(m, values) on a valid submit
AstView(source, on_select=show_lines)     # node.data: (first, last) line
''', State())
