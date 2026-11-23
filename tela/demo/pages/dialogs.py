"""Janelas: alert, confirm, choose, prompt, palette e toast, todos como efeitos do App."""

from __future__ import annotations

from ... import (
    Button,
    Cancelled,
    Click,
    Closed,
    Confirmed,
    Key,
    Model,
    Picked,
    Prompted,
    Rule,
    Text,
    Update,
    alert,
    choose,
    col,
    confirm,
    markup,
    palette,
    prompt,
    row,
    toast,
)
from ..page import Ctx, Page

KINDS = ("info", "success", "warning", "error")
ACTIONS = (("a", "alert", "modal informativo"), ("c", "confirm", "pergunta sim/não"),
           ("o", "choose", "várias opções em botões"), ("p", "prompt", "pede um texto"),
           ("l", "palette", "lista com busca"), ("n", "toast", "notificação"))


class State(Model):
    reply: str = "nenhuma ainda"
    toasts: int = 0


def view(s: State, ctx: Ctx):
    buttons = [Button(f"{name} ({k})", variant="primary" if i == 0 else "default", id=("action", k))
               for i, (k, name, _) in enumerate(ACTIONS)]
    return col(
        Text("Efeitos: o App abre o diálogo, cuida das teclas e manda a resposta como mensagem."),
        row(*buttons, gap=2),
        markup(f"[$muted]última resposta:[/] [bold]{s.reply}"),
        Rule(),
        *(Text((f"  {k}  ", "bold $primary"), (f"{name:<8}", "bold"), (desc, "$muted")) for k, name, desc in ACTIONS),
        gap=1,
    )


update = Update()


def run(s: State, key: str):
    match key:
        case "a":
            return s, alert("Isto é um alert(): um Modal que fecha com qualquer tecla.", title="Alert", tag="a")
        case "c":
            return s, confirm("Apagar o arquivo de exemplo?", yes="Apagar", danger=True, tag="c")
        case "o":
            return s, choose("Como quer continuar?", ["Salvar", "Descartar", "Voltar"], title="Choose", tag="o")
        case "p":
            return s, prompt("Como você se chama?", title="Prompt", placeholder="seu nome", tag="p")
        case "l":
            return s, palette([("maçã", "fruta"), ("cenoura", "legume"), ("arroz", "grão"), ("banana", "fruta")],
                              title="Palette", tag="l")
        case "n":
            kind = KINDS[s.toasts % len(KINDS)]
            return s.set(toasts=s.toasts + 1), toast(f"um toast do tipo {kind}", kind, kind.capitalize())
    return None


@update.key(*(k for k, _, _ in ACTIONS), help="abre o diálogo da letra")
def by_key(s: State, key: Key):
    return run(s, key.name)


@update.on(Click, target=("action", str))
def by_click(s: State, msg: Click):
    return run(s, msg.target[1])


@update.on((Confirmed, Cancelled, Prompted, Picked, Closed))
def reply(s: State, msg) -> State:
    return s.set(reply=repr(msg))


PAGE = Page("Janelas", "App", "alert, confirm, choose, prompt, palette e toast como efeitos", view, '''
return m, confirm("Apagar?", tag="apagar")
@update.on(Confirmed, tag="apagar")         # a resposta chega como mensagem
def apagar(m): ...
return m, choose("Continuar?", ["Salvar", "Descartar"])   prompt("Nome?")   toast("salvo")
''', State(), update)
