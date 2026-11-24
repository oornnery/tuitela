"""Forms extra: a declarative Form with validation and submit; AstView next to the code it reads."""

from __future__ import annotations

import re

from .... import Click, Code, Focus, Key, Model, Panel, Text, Update, clamp, col, flatten_tree, row, toast
from ....widgets.astview import AstView, ast_span, ast_tree
from ....widgets.form import Form, FormItem, FormState
from ...page import Ctx, Page

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MIN_NAME = 2
SAMPLE = '''def greet(name, times=2):
    for _ in range(times):
        print("hi", name)

greet("ada")'''
PANES = ("form", "ast")
SWITCH_KEY = "f2"


def check_email(value: str) -> str | None:
    return None if EMAIL.fullmatch(value) else "invalid e-mail"


def check_name(value: str) -> str | None:
    return None if len(value.strip()) >= MIN_NAME else f"at least {MIN_NAME} letters"


FORM = FormState((
    FormItem("name", "Name", required=True, validate=check_name, placeholder="your name", max_length=30),
    FormItem("email", "E-mail", required=True, validate=check_email, placeholder="you@example.com"),
    FormItem("plan", "Plan", "choice", options=("free", "pro")),
    FormItem("terms", "I accept the terms", "check", required=True),
), id="signup", submit="Sign up")


class State(Model):
    focus: Focus = Focus(PANES)
    form: FormState = FORM
    sent: str = ""
    sel: int = 0
    open: frozenset = frozenset({(0,), (0, 1)})


def rows_of(s: State):
    return flatten_tree(ast_tree(SAMPLE), s.open)


def view(s: State, ctx: Ctx):
    on_form, on_ast = ctx.focused and s.focus.is_on("form"), ctx.focused and s.focus.is_on("ast")
    span = ast_span(SAMPLE, s.sel, s.open)
    lines = set(range(span[0], span[1] + 1)) if span else set()
    sent = Text(f"sent: {s.sent}" if s.sent else "fill in and press enter on the button (or ctrl+s)", style="$muted")
    return row(
        Panel(col(Form(s.form, focused=on_form), sent, gap=1), title="Form", focused=on_form, id="form", grow=1),
        col(
            Panel(AstView(SAMPLE, s.sel, s.open, focused=on_ast, id="ast"), title="AstView", focused=on_ast,
                  grow=1),
            Panel(Code(SAMPLE, highlight_lines=lines), title="code"),
            Text(f"{SWITCH_KEY} or a click switches pane · ↑/↓ move · enter opens", style="$muted"),
            grow=1,
        ),
        gap=1,
    )


update = Update()


def on_form(s: State) -> bool:
    return s.focus.is_on("form")


@update.on((Key, Click), when=on_form)
def submit(s: State, msg):
    values = s.form.submitted(msg)
    if values is None:
        return None
    sent = ", ".join(f"{k}={v}" for k, v in values.items())
    return s.set(form=s.form.reset(), sent=sent), toast(f"welcome, {values['name']}", "success", "Form")


@update.on(Click, when=lambda s: not on_form(s))
def click_form(s: State, msg: Click):
    """A click on a form field while the tree has the focus: focus the form, then handle the click there."""
    return update(s.set(focus=s.focus.to("form")), msg) if s.form.handles(msg) else None


update.bind("form", when=on_form)


@update.key(SWITCH_KEY, help="switch pane")
def switch(s: State) -> State:
    return s.set(focus=s.focus.next())


@update.on(Click, target=lambda t: t in PANES)
def click_pane(s: State, msg: Click) -> State:
    return s.set(focus=s.focus.to(msg.target))


@update.key("up", "k", "down", "j", help="move", when=lambda s: s.focus.is_on("ast"))
def move(s: State, key: Key) -> State:
    step = -1 if key.name in ("up", "k") else 1
    return s.set(sel=clamp(s.sel + step, 0, len(rows_of(s)) - 1))


@update.key("enter", " ", "right", "left", help="open/close", when=lambda s: s.focus.is_on("ast"))
def toggle(s: State) -> State:
    node = rows_of(s)[s.sel].node
    return s.set(open=s.open ^ {node.id}) if node.children else s


@update.on(Click, target=("ast", int))
def click_node(s: State, msg: Click) -> State:
    clicked = s.set(sel=msg.target[1], focus=s.focus.to("ast"))
    return toggle(clicked) if msg.target[1] == s.sel else clicked


PAGE = Page("Forms extra", "Input", "Declarative Form with validation; AstView with the selected lines", view, '''
form = FormState((FormItem("email", "E-mail", required=True, validate=check),
                  FormItem("terms", "I accept", "check", required=True)), id="f")
values = m.form.submitted(msg)    # before update.bind("form"): a valid submit
Form(m.form)      AstView(source, m.sel, m.open)      ast_span(source, m.sel, m.open)
''', State(), update, typing=lambda s: s.focus.is_on("form") and s.form.typing)
