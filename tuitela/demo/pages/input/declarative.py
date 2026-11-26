"""Forms extra: a declarative Form in two steps (Next checks each one) with validation, a multi-select field
and submit; the syntax tree next to the code it reads."""

from __future__ import annotations

import re

from .... import Code, Col, Model, Panel, Row, Text, Tree, TreeNode, ast_tree, fx
from ....widgets.input.form import Form, FormItem, FormState
from ...page import Page

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MIN_NAME = 2
EXTRAS = ("backups", "support", "domain")
MAX_EXTRAS = 2
SAMPLE = '''def greet(name, times=2):
    for _ in range(times):
        print("hi", name)

greet("ada")'''


def check_email(value: str) -> str | None:
    return None if EMAIL.fullmatch(value) else "invalid e-mail"


def check_name(value: str) -> str | None:
    return None if len(value.strip()) >= MIN_NAME else f"at least {MIN_NAME} letters"


FORM = FormState((
    FormItem("name", "Name", required=True, validate=check_name, placeholder="your name", max_length=30,
             page="Account"),
    FormItem("email", "E-mail", required=True, validate=check_email, placeholder="you@example.com",
             page="Account"),
    FormItem("plan", "Plan", "choice", options=("free", "pro"), page="Plan"),
    FormItem("extras", "Extras", "multi", options=EXTRAS, maximum=MAX_EXTRAS, hint=f"up to {MAX_EXTRAS}",
             page="Plan"),
    FormItem("terms", "I accept the terms", "check", required=True, page="Plan"),
), submit="Sign up")


class State(Model):
    form: FormState = FORM
    sent: str = ""
    lines: tuple[int, int] | None = None  # (first, last) line of the marked syntax node


def shown(value) -> str:
    """A value as the page shows it: the options of a multi joined with +."""
    return "+".join(value) if isinstance(value, tuple) else str(value)


def send(s: State, values: dict):
    sent = ", ".join(f"{k}={shown(v)}" for k, v in values.items())
    return s.set(form=s.form.reset(), sent=sent), fx.toast(f"welcome, {values['name']}", "success", "Form")


def show_lines(s: State, node: TreeNode) -> State:
    return s.set(lines=node.data)


def view(s: State):
    lines = set(range(s.lines[0], s.lines[1] + 1)) if s.lines else set()
    with Row(gap=1):
        with Panel(title="Form", grow=1), Col(gap=1):
            yield Form(s.form, on_submit=send)
            yield Text(f"sent: {s.sent}" if s.sent else "fill in and press enter on the button", style="$muted")
        with Col(grow=1):
            with Panel(title="Tree(ast_tree(source))", grow=1):
                yield Tree(ast_tree(SAMPLE), on_pick=show_lines)
            with Panel(title="code"):
                yield Code(SAMPLE, highlight_lines=lines)
            yield Text("↑/↓ move · enter marks the lines · →/← open and close", style="$muted")


PAGE = Page("Forms extra", "Input", "Form in steps with validation and a multi; a syntax tree", view, '''
form = FormState((
    FormItem("email", "E-mail", required=True, validate=check, page="Account"),
    FormItem("extras", "Extras", "multi", options=EXTRAS, maximum=2, page="Plan"),
    FormItem("terms", "I accept", "check", required=True, page="Plan")))
Form(m.form, on_submit=send)    # Back and Next per page; send(m, values) at the end
Tree(ast_tree(source), on_pick=show_lines)     # node.data: (first, last) line
''', State())
