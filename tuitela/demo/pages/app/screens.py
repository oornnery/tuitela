"""Screens: push(model, view, update, on_close=) opens a screen above, pop(value) closes it with an answer."""

from __future__ import annotations

from .... import Button, Center, Col, Field, Footer, Input, Model, Panel, Row, Text, Update, markup, pop, push
from ...page import Page

SCREEN_WIDTH = 60


class Rename(Model):
    """The model of the pushed screen: its own state, apart from the page's."""

    name: Field = Field()
    level: int = 1


def save(r: Rename, _text: str = ""):
    return r, pop(r.name.value.strip() or None)


def cancel(r: Rename):
    return r, pop(None)


def deeper(r: Rename):
    """Screens stack: this one opens another above it; its answer comes back here."""
    return r, push(Rename(Field(r.name.value), r.level + 1), screen, screen_update, on_close=nested)


def nested(r: Rename, name: str | None) -> Rename:
    return r.set(name=Field(name)) if name else r


screen_update = Update()


@screen_update.key("esc", help="back")
def back(r: Rename):
    return cancel(r)


def screen(r: Rename):
    with Center(grow=1), Panel(title=f"Rename · level {r.level}", padding=(1, 2), width=SCREEN_WIDTH), Col(gap=1):
        yield Text(f"screen {r.level}: a model, a view and an update of its own", style="$muted")
        yield Input(r.name, placeholder="a new name", on_submit=save, on_cancel=cancel)
        with Row(gap=2):
            yield Button("Save", variant="primary", on_click=save)
            yield Button("Cancel", on_click=cancel)
            yield Button("Deeper", on_click=deeper)
        yield Footer()



class State(Model):
    name: str = "untitled"
    answers: tuple[str, ...] = ()


def renamed(s: State, name: str | None) -> State:
    """`on_close`: the value given to pop() (None when the screen was cancelled)."""
    answer = "cancelled" if name is None else repr(name)
    return s.set(name=name or s.name, answers=(*s.answers, answer)[-3:])


update = Update()


@update.key("r", "enter", help="rename")
def open_screen(s: State):
    return s, push(Rename(Field(s.name)), screen, screen_update, on_close=renamed)


def view(s: State):
    with Col(gap=1):
        yield markup(f"[$muted]name:[/] [bold]{s.name}")
        yield Row(Button("Rename… (r)", variant="primary", on_click=open_screen))
        yield Text("answers: " + (", ".join(s.answers) or "none yet"), style="$muted")
        yield Text("the screen above gets the keys and the focus; esc or Cancel pops it with None", style="$muted")


PAGE = Page("Screens", "App", "push a screen with its own model; pop(value) answers", view, '''
return m, push(Rename(Field(m.name)), rename_view, rename_update, on_close=renamed)
def save(r): return r, pop(r.name.value)       # renamed(m, value) runs below
def cancel(r): return r, pop(None)             # screens stack: push again from there
''', State(), update)
