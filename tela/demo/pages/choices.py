"""Escolhas: RadioGroup, MultiSelect, Stepper, KeyValueEditor e ClosableTabs."""

from __future__ import annotations

from ... import (
    Button,
    Click,
    ClosableTabs,
    Focus,
    KeyValueEditor,
    KeyValueState,
    Model,
    MultiSelect,
    MultiSelectState,
    Panel,
    RadioGroup,
    Stepper,
    Text,
    Update,
    clamp,
    col,
    remove_at,
    row,
)
from ..page import Ctx, Page

SIZES = ("pequeno", "médio", "grande")
LANGS = ("Python", "Rust", "Go", "Lua", "Zig")
STEPS = ("Conta", "Perfil", "Revisão")
FILES = ("main.py", "README.md", "notas.txt", "dados.json")
PARTS = ("radio", "multi", "passos", "kv", "abas")


class State(Model):
    focus: Focus = Focus(PARTS)
    size: int = 0
    langs: MultiSelectState = MultiSelectState(count=len(LANGS), chosen=frozenset({0}))
    step: int = 0
    kv: KeyValueState = KeyValueState()
    tabs: tuple[str, ...] = FILES
    tab: int = 0


def on(s: State, ctx: Ctx, part: str) -> bool:
    return ctx.focused and s.focus.is_on(part)


def view(s: State, ctx: Ctx):
    chosen = ", ".join(LANGS[i] for i in sorted(s.langs.chosen)) or "nenhuma"
    tabs = (ClosableTabs(s.tabs, s.tab, id="aba") if s.tabs
            else Text("todas fechadas (r reabre)", style="$muted"))
    left = col(
        Panel(RadioGroup(SIZES, s.size, focused=on(s, ctx, "radio"), id="tamanho"), title="RadioGroup",
              focused=on(s, ctx, "radio"), id="radio"),
        Panel(MultiSelect(LANGS, s.langs, focused=on(s, ctx, "multi"), id="lingua"),
              Text(chosen, style="$muted", wrap=False), title="MultiSelect (espaço, a, n)",
              focused=on(s, ctx, "multi"), id="multi"),
        width=34,
    )
    right = col(
        Panel(Stepper(STEPS, s.step), row(Button("Voltar", id="voltar"), Text(" "), Button("Avançar", id="avancar")),
              title="Stepper (←/→)", focused=on(s, ctx, "passos"), id="passos"),
        Panel(KeyValueEditor(s.kv, focused=on(s, ctx, "kv")), title="KeyValueEditor (enter cria · ctrl+d apaga)",
              focused=on(s, ctx, "kv"), id="kv"),
        Panel(tabs, title="ClosableTabs (←/→ · x fecha)", focused=on(s, ctx, "abas"), id="abas"),
        grow=1,
    )
    return row(left, right, gap=1)


update = Update()


@update.key("tab", "shift+tab", when=lambda s: s.focus.is_on("kv"))
def kv_cells(s: State, key):
    """tab anda pelas células do editor; na última (ou na primeira) segue para o próximo painel."""
    moved = s.kv.handle(key)
    return s.set(kv=moved) if moved != s.kv else None


update.focus("focus", help="próximo painel")
update.bind("langs", when=lambda s: s.focus.is_on("multi"))
update.bind("kv", when=lambda s: s.focus.is_on("kv"))


@update.key("up", "down", when=lambda s: s.focus.is_on("radio"))
def radio_keys(s: State, key) -> State:
    return s.set(size=clamp(s.size + (1 if key.name == "down" else -1), 0, len(SIZES) - 1))


@update.key("right", when=lambda s: s.focus.is_on("passos"), help="avança")
def advance(s: State) -> State:
    return s.set(step=min(s.step + 1, len(STEPS)))


@update.key("left", when=lambda s: s.focus.is_on("passos"), help="volta")
def back(s: State) -> State:
    return s.set(step=max(s.step - 1, 0))


@update.key("left", "right", when=lambda s: s.focus.is_on("abas") and bool(s.tabs))
def switch_tab(s: State, key) -> State:
    return s.set(tab=(s.tab + (1 if key.name == "right" else -1)) % len(s.tabs))


@update.key("x", when=lambda s: s.focus.is_on("abas") and bool(s.tabs), help="fecha a aba")
def close_key(s: State) -> State:
    return close(s, s.tab)


@update.key("r", when=lambda s: s.focus.is_on("abas"), help="reabre as abas")
def reopen(s: State) -> State:
    return s.set(tabs=FILES, tab=0)


def close(s: State, index: int) -> State:
    tabs = remove_at(s.tabs, index)
    return s.set(tabs=tabs, tab=clamp(s.tab if s.tab < index else s.tab - 1, 0, max(0, len(tabs) - 1)))


@update.on(Click, target=("tamanho", int))
def click_radio(s: State, msg: Click) -> State:
    return s.set(size=msg.target[1], focus=s.focus.to("radio"))


@update.on(Click, target=("lingua", int))
def click_lang(s: State, msg: Click) -> State:
    langs = s.langs.set(cursor=msg.target[1]).toggle(msg.target[1])
    return s.set(langs=langs, focus=s.focus.to("multi"))


@update.on(Click, target=("aba", int))
def click_tab(s: State, msg: Click) -> State:
    return s.set(tab=msg.target[1], focus=s.focus.to("abas"))


@update.on(Click, target=("aba", "close", int))
def click_close(s: State, msg: Click) -> State:
    return close(s, msg.target[2]).set(focus=s.focus.to("abas"))


@update.on(Click, target="avancar")
def click_advance(s: State) -> State:
    return advance(s).set(focus=s.focus.to("passos"))


@update.on(Click, target="voltar")
def click_back(s: State) -> State:
    return back(s).set(focus=s.focus.to("passos"))


PAGE = Page("Escolhas", "Entrada", "RadioGroup, MultiSelect, Stepper, KeyValueEditor e ClosableTabs", view, '''
RadioGroup(["pequeno", "médio"], m.tamanho)   MultiSelect(LINGUAS, m.linguas)
Stepper(["Conta", "Perfil", "Revisão"], m.passo)   KeyValueEditor(m.cabecalhos)
ClosableTabs(m.abas, m.aba, id="aba")    # Click: ("aba", i) e ("aba", "close", i)
''', State(), update, typing=lambda s: s.focus.is_on("kv"))
