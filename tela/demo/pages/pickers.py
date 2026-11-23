"""Seletores: diálogos prontos para abrir e salvar arquivo, escolher pasta, data e cor."""

from __future__ import annotations

from ... import (
    Button,
    Cancelled,
    Click,
    Model,
    Panel,
    Picked,
    Style,
    Text,
    Update,
    col,
    pick_color,
    pick_date,
    pick_file,
    row,
)
from ..page import Ctx, Page

START_COLOR = "#7aa2f7"
SWATCH = " " * 12
LABEL_WIDTH = 9
DIALOGS = {  # tag: (rótulo do botão, tecla)
    "arquivo": ("Arquivo", "f"),
    "salvar": ("Salvar", "s"),
    "pasta": ("Pasta", "p"),
    "data": ("Data", "d"),
    "cor": ("Cor", "c"),
}


class State(Model):
    file: str = "—"
    saved: str = "—"
    folder: str = "—"
    day: str = "—"
    color: str = START_COLOR
    last: str = "nenhum diálogo aberto ainda"


def answer(label: str, value: str) -> Text:
    return Text((label.ljust(LABEL_WIDTH), "$muted"), (value, "bold"), wrap=False)


def view(s: State, ctx: Ctx):
    buttons = [Button(f"{label} ({key})", variant="primary", id=tag) for tag, (label, key) in DIALOGS.items()]
    swatch = Text(" " * LABEL_WIDTH, (SWATCH, Style(bg=s.color)), wrap=False)
    return col(
        row(*buttons, gap=2),
        Panel(answer("arquivo", s.file), answer("salvar", s.saved), answer("pasta", s.folder), answer("data", s.day),
              answer("cor", s.color), swatch, swatch, title="Últimas respostas"),
        Text(s.last, style="$muted"),
        Text("um arquivo arrastado para o terminal com o diálogo aberto é escolhido na hora", style="$muted"),
        gap=1,
    )


def open_dialog(s: State, tag: str):
    match tag:
        case "arquivo":
            return s, pick_file(".", tag="arquivo")
        case "salvar":
            return s, pick_file(".", tag="salvar", save=True, name="notas.txt")
        case "pasta":
            return s, pick_file(".", tag="pasta", only_dirs=True)
        case "data":
            return s, pick_date(tag="data")
    return s, pick_color(s.color, tag="cor")


update = Update()


@update.key("f", "s", "p", "d", "c", help="abre um diálogo")
def by_key(s: State, key):
    return open_dialog(s, next(tag for tag, (_, k) in DIALOGS.items() if k == key.name))


@update.on(Click, target=lambda t: t in DIALOGS)
def by_click(s: State, msg: Click):
    return open_dialog(s, msg.target)


@update.on(Picked, tag=lambda t: t in DIALOGS)
def picked(s: State, msg: Picked) -> State:
    match msg.tag:
        case "arquivo":
            s = s.set(file=msg.value.name)
        case "salvar":
            s = s.set(saved=f"{msg.value.parent.name}/{msg.value.name} (o demo não grava nada)")
        case "pasta":
            s = s.set(folder=str(msg.value))
        case "data":
            s = s.set(day=f"{msg.value:%d/%m/%Y}")
        case "cor":
            s = s.set(color=msg.value)
    return s.set(last=f"Picked({msg.tag!r}, …)")


@update.on(Cancelled, tag=lambda t: t in DIALOGS)
def cancelled(s: State, msg: Cancelled) -> State:
    return s.set(last=f"Cancelled({msg.tag!r}): nada mudou")


PAGE = Page("Seletores", "Entrada", "diálogos para escolher arquivo, pasta, data e cor", view, '''
return m, pick_file(".", tag="arq")           # Picked("arq", Path); only_dirs=True
return m, pick_file(".", save=True, name="notas.txt")   # nome do arquivo; confirma antes de sobrescrever
return m, pick_date(tag="data")               # Picked("data", date)
return m, pick_color("#7aa2f7", tag="cor")    # Picked("cor", "#rrggbb")
''', State(), update)
