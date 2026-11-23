"""Formulário: Input, TextArea, Switch, Select, Checkbox e Button com foco por tab."""

from __future__ import annotations

from ... import (
    Box,
    Button,
    Checkbox,
    Click,
    Field,
    Input,
    Key,
    Model,
    Panel,
    Select,
    Switch,
    Text,
    TextArea,
    Update,
    clamp,
    col,
    row,
    toast,
)
from ...core.focus import Focus
from ..page import Ctx, Page

FIELDS = ("nome", "notas", "ativo", "modo", "termos", "salvar")
TEXT_FIELDS = ("nome", "notas")
MODES = ("automático", "manual", "desligado")


class State(Model):
    focus: Focus = Focus(FIELDS)
    name: Field = Field()
    notes: Field = Field(multiline=True)
    active: bool = True
    mode: int = 0
    mode_open: bool = False
    mode_hl: int = 0
    agree: bool = False


def line(label: str, widget, height: int = 1):
    if not isinstance(widget, Box):
        widget = Box(widget, padding=(0, 0, 0, 1))
    return row(Text(label, style="$muted", width=10), widget, height=height)


def view(s: State, ctx: Ctx):
    f = s.focus.current if ctx.focused else None
    surface = "on $surface"
    return Panel(
        col(
            line("Nome", Box(Input(s.name, placeholder="seu nome", focused=f == "nome"), style=surface,
                             padding=(0, 1), grow=1, id="nome")),
            line("Notas", Box(TextArea(s.notes, placeholder="escreva algo…", focused=f == "notas"), style=surface,
                              padding=(0, 1), grow=1, id="notas"), height=4),
            line("Ativo", Switch(s.active, "receber avisos", focused=f == "ativo", id="ativo")),
            line("Modo", Select(MODES, s.mode, open=s.mode_open, focused=f == "modo", highlighted=s.mode_hl,
                                width=20, id="modo")),
            line("", Checkbox("aceito os termos", s.agree, focused=f == "termos", id="termos")),
            line("", Button("Salvar", variant="primary", focused=f == "salvar", width=12, id="salvar")),
            gap=1,
        ),
        title="Formulário",
        focused=ctx.focused,
        padding=(1, 2),
        grow=1,
    )


update = Update()


def on(name: str):
    return lambda s: s.focus.is_on(name)


def not_typing(s: State) -> bool:
    return s.focus.current not in TEXT_FIELDS


def save(s: State):
    if not s.name.value.strip():
        return s.set(focus=s.focus.to("nome")), toast("preencha o nome", "error", "Formulário")
    if not s.agree:
        return s.set(focus=s.focus.to("termos")), toast("aceite os termos", "warning", "Formulário")
    return s, toast(f"{s.name.value} salvo ({MODES[s.mode]})", "success", "Formulário")


@update.on(Click, target=("modo", int))
def click_option(s: State, msg: Click) -> State:
    return s.set(mode=msg.target[1], mode_open=False, focus=s.focus.to("modo"))


@update.on(Click, target=lambda t: t in FIELDS)
def click_field(s: State, msg: Click):
    s = s.set(focus=s.focus.to(msg.target))
    return activate(s) if msg.target not in TEXT_FIELDS else s


@update.on(Key, when=lambda s: s.focus.is_on("modo") and s.mode_open)
def select_keys(s: State, key: Key) -> State:
    match key.name:
        case "up" | "down":
            return s.set(mode_hl=clamp(s.mode_hl + (1 if key.name == "down" else -1), 0, len(MODES) - 1))
        case "enter" | " ":
            return s.set(mode=s.mode_hl, mode_open=False)
        case "esc":
            return s.set(mode_open=False)
    return s


# tab/shift+tab e clique nos ids; os cliques acima vêm antes porque também ativam o campo
update.focus("focus", help="próximo campo")


def next_field(s: State) -> State:
    return s.set(focus=s.focus.next())


def prev_field(s: State) -> State:
    return s.set(focus=s.focus.prev())


@update.on(Key, when=on("nome"))
def type_name(s: State, key: Key):
    if key.name in ("down", "enter"):
        return next_field(s)
    if key.name == "up":
        return prev_field(s)
    return s.set(name=s.name.handle(key)) if s.name.handles(key) else None


@update.on(Key, when=on("notas"))
def type_notes(s: State, key: Key):
    return s.set(notes=s.notes.handle(key)) if s.notes.handles(key) else None


@update.key("down", "j", when=not_typing)
def down(s: State) -> State:
    return next_field(s)


@update.key("up", "k", when=not_typing)
def up(s: State) -> State:
    return prev_field(s)


@update.key("enter", " ", help="ativa", when=not_typing)
def activate(s: State):
    match s.focus.current:
        case "ativo":
            return s.set(active=not s.active)
        case "termos":
            return s.set(agree=not s.agree)
        case "modo":
            return s.set(mode_open=True, mode_hl=s.mode)
    return save(s)


PAGE = Page("Formulário", "Entrada", "Input, TextArea, Switch, Select, Checkbox e Button", view, '''
nome: Field = Field()                          # no model
m.set(nome=m.nome.handle(key))                 # no update
Input(m.nome, placeholder="seu nome")          # na view
return m, toast("salvo", "success")            # o App mostra e some sozinho
''', State(), update, typing=lambda s: s.focus.current in TEXT_FIELDS)
