"""Autocomplete: campo com sugestões num dropdown flutuante (por prefixo ou busca aproximada)."""

from __future__ import annotations

from ... import Autocomplete, Click, FormField, Key, Model, Suggest, Text, Update, col
from ..page import Ctx, Page

HEADERS = (
    ("Accept", "tipos de mídia que o cliente aceita"), ("Accept-Charset", "conjuntos de caracteres aceitos"),
    ("Accept-Encoding", "compressões aceitas"), ("Accept-Language", "idiomas preferidos"),
    ("Authorization", "credenciais do pedido"), ("Cache-Control", "regras de cache"),
    ("Content-Type", "tipo do corpo enviado"), ("Cookie", "cookies guardados"), ("Origin", "origem do pedido"),
    ("User-Agent", "quem está fazendo o pedido"), ("X-Request-ID", "identificador do pedido"),
)
LANGS = ("Python", "Rust", "Go", "Haskell", "Elixir", "TypeScript", "JavaScript", "Lua", "Zig", "OCaml", "Ruby",
         "Kotlin", "Swift", "Clojure", "Erlang")
ITEMS = (HEADERS, LANGS)


class State(Model):
    fields: tuple[Suggest, ...] = (Suggest(), Suggest(fuzzy=True))
    sel: int = 0


def view(s: State, ctx: Ctx):
    def on(i: int) -> bool:
        return ctx.focused and s.sel == i

    return col(
        FormField("Cabeçalho HTTP (prefixo)", Autocomplete(s.fields[0], HEADERS, placeholder="digite Acc…",
                                                         focused=on(0), id="ac0"),
                  hint="↑/↓ escolhe · tab ou enter aceita · esc fecha", focused=on(0), id=("ac", 0)),
        FormField("Linguagem (busca aproximada)", Autocomplete(s.fields[1], LANGS, placeholder="digite pyt, tsc, hkl…",
                                                             focused=on(1), id="ac1"),
                  hint="fuzzy=True: as letras só precisam aparecer em ordem", focused=on(1), id=("ac", 1)),
        Text("O dropdown flutua por cima do que vem abaixo e sobe quando não cabe.", style="$muted"),
        Text(f"valores: {s.fields[0].value or '—'} · {s.fields[1].value or '—'}", style="$muted"),
        gap=1,
    )


update = Update()


@update.on(Key)
def keys(s: State, key: Key):
    field, items = s.fields[s.sel], ITEMS[s.sel]
    if field.showing(items) or key.name not in ("tab", "shift+tab", "down", "up"):
        if not field.handles(key, items):
            return None
        fields = list(s.fields)
        fields[s.sel] = field.handle(key, items)
        return s.set(fields=tuple(fields))
    return s.set(sel=(s.sel + 1) % len(ITEMS))  # sem dropdown aberto: tab/↑/↓ trocam de campo


@update.on(Click, target=("ac", int))
def focus_field(s: State, msg: Click) -> State:
    return s.set(sel=msg.target[1])


@update.on(Click, target=(lambda t: t in ("ac0", "ac1"), int))
def pick(s: State, msg: Click) -> State:
    i = int(msg.target[0][-1])
    fields = list(s.fields)
    fields[i] = fields[i].pick(ITEMS[i], msg.target[1])
    return s.set(fields=tuple(fields), sel=i)


PAGE = Page("Autocomplete", "Entrada", "sugestões num dropdown flutuante, por prefixo ou busca aproximada", view, '''
campo: Suggest = Suggest()                        # no model (fuzzy=True para busca aproximada)
m.set(campo=m.campo.handle(key, ITENS))           # no update
Autocomplete(m.campo, ITENS, placeholder="…")     # ITENS: textos ou pares (texto, descrição)
''', State(), update, typing=lambda s: True)
