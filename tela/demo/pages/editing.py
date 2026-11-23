"""Edição: TextArea com desfazer/refazer, seleção, busca com `Field.find` e cópia para a área de transferência."""

from __future__ import annotations

from ... import Field, Focus, Help, Input, Model, Panel, Text, TextArea, Update, col, copy, row, toast
from ..page import Ctx, Page

SAMPLE = """Segunda: comprar maçã e banana.
Terça: estudar Python e Rust.
Quarta: revisar o arquivo notas.txt.
Quinta: estudar Go; sexta: descansar."""
KEYS = (("ctrl+z / ctrl+y", "desfaz / refaz"), ("shift+setas", "seleciona"), ("ctrl+←/→", "palavra"),
        ("ctrl+a", "tudo"), ("ctrl+w", "apaga palavra"), ("alt+c", "copia"), ("tab", "busca"))


class State(Model):
    focus: Focus = Focus(("texto", "busca"))
    text: Field = Field(SAMPLE, cursor=0, multiline=True)
    query: Field = Field("estudar")
    copied: str = ""


def view(s: State, ctx: Ctx):
    sel = s.text.selection
    status = f"seleção {sel[0]}–{sel[1]}: {s.text.selected_text!r}" if sel else f"cursor em {s.text.cursor}"
    return col(
        Panel(TextArea(s.text, focused=ctx.focused and s.focus.is_on("texto"), line_numbers=True, id="texto"),
              title="TextArea", focused=ctx.focused and s.focus.is_on("texto")),
        row(Text("buscar ", style="$muted"),
            Input(s.query, placeholder="texto…", focused=ctx.focused and s.focus.is_on("busca"), id="busca", grow=1),
            Text("  enter: próxima · shift+enter: anterior", style="$muted")),
        Text(status, style="$muted", wrap=False),
        Text(f"copiado: {s.copied!r}" if s.copied else "selecione um trecho e aperte alt+c", style="$muted"),
        Help(KEYS),
        gap=1,
    )


update = Update()
update.focus("focus", help="texto/busca")


@update.key("alt+c", help="copia a seleção")
def copy_selection(s: State):
    text = s.text.copy()
    if not text:
        return s, toast("nada selecionado", "warning")
    return s.set(copied=text), [copy(text), toast(f"{len(text)} caracteres copiados", "success")]


@update.key("enter", "shift+enter", when=lambda s: s.focus.is_on("busca"))
def find(s: State, key) -> State:
    return s.set(text=s.text.find(s.query.value, backwards=key.name == "shift+enter"))


update.bind("text", when=lambda s: s.focus.is_on("texto"))
update.bind("query", when=lambda s: s.focus.is_on("busca"))


PAGE = Page("Edição", "Entrada", "TextArea com desfazer, seleção, busca e cópia", view, '''
texto: Field = Field("...", multiline=True)    update.bind("texto")
m.set(texto=m.texto.find("estudar"))          # seleciona a próxima ocorrência
return m, [copy(m.texto.copy()), toast("copiado")]
''', State(), update, typing=lambda s: True)
