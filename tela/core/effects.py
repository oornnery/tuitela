"""Efeitos que o App executa por você: devolva-os como cmd no `update`.

    return m, toast("salvo", "success")
    return m, confirm("Sair?", tag="sair")         # depois chega Confirmed("sair") ou Cancelled("sair")
    return m, prompt("Nome:", tag="nome")          # depois chega Prompted("nome", valor)
    return m, palette(["abrir", "salvar"], tag="cmd")   # depois chega Picked("cmd", valor)
    return m, pick_theme()                          # prévia ao navegar; Picked("theme", nome)
    return m, send(Msg())                           # entrega uma mensagem no próximo ciclo

Diálogos ficam por cima da tela e recebem as teclas e cliques enquanto estão abertos.
Assinaturas (`every`) vêm do `subscriptions(model)` do App: ligam e desligam sozinhas.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ..layout.overlay import Modal
from ..layout.stack import row, spacer
from ..render.node import Node, Text
from ..render.theme import SetTheme, current_theme
from ..widgets.forms import Button, Input
from ..widgets.lists import Help, ListView
from ..widgets.pickers import ThemePicker, theme_names
from .keys import Click, Key, MouseMove, Scroll
from .state import Field, Selection


class Effect:
    """Base dos efeitos tratados pelo App (não chegam ao update)."""


@dataclass(frozen=True)
class Send(Effect):
    msg: Any


@dataclass(frozen=True)
class ShowToast(Effect):
    message: str
    kind: str = "info"
    title: str | None = None
    seconds: float = 3.0


@dataclass(frozen=True)
class Copy(Effect):
    """Copia texto para a área de transferência do terminal (OSC 52)."""

    text: str


@dataclass(frozen=True)
class OpenDialog(Effect):
    dialog: Any


@dataclass(frozen=True)
class Every:
    """Assinatura: entrega `msg` a cada `seconds` enquanto estiver na lista de `subscriptions`."""

    seconds: float
    msg: Hashable


def send(msg: Any) -> Send:
    return Send(msg)


def copy(text: str) -> Copy:
    """Copia `text` para a área de transferência (funciona também por SSH, se o terminal aceitar OSC 52)."""
    return Copy(text)


def toast(message: str, kind: str = "info", title: str | None = None, seconds: float = 3.0) -> ShowToast:
    return ShowToast(message, kind, title, seconds)


def every(seconds: float, msg: Hashable) -> Every:
    if seconds <= 0:
        raise ValueError("every: seconds precisa ser > 0")
    return Every(seconds, msg)


# ---------------------------------------------------------------- mensagens de resposta


@dataclass(frozen=True)
class Confirmed:
    tag: Hashable


@dataclass(frozen=True)
class Cancelled:
    tag: Hashable


@dataclass(frozen=True)
class Prompted:
    tag: Hashable
    value: str


@dataclass(frozen=True)
class Closed:
    tag: Hashable


@dataclass(frozen=True)
class Picked:
    tag: Hashable
    value: Any


@dataclass(frozen=True)
class Changed:
    """Um ajuste do diálogo `settings` mudou: `key` é o nome do ajuste, `value` o valor novo."""

    tag: Hashable
    key: str
    value: Any


# ---------------------------------------------------------------- diálogos
# handle(evento) -> (diálogo ou None para fechar, [mensagens ou efeitos])

_CLOSE_ON = ("esc",)


@dataclass(frozen=True)
class ConfirmDialog:
    question: str
    title: str
    yes: str
    no: str
    tag: Hashable
    danger: bool
    also: tuple[str, ...] = ()  # teclas extras que confirmam (ex.: ctrl+c de novo para sair)
    choice: int = 1  # 0 = sim, 1 = não (padrão seguro)

    def handle(self, ev: Any):
        match ev:
            case Key(name="left" | "right" | "tab" | "shift+tab"):
                return replace(self, choice=1 - self.choice), []
            case Key(name="enter" | " "):
                return None, [Confirmed(self.tag) if self.choice == 0 else Cancelled(self.tag)]
            case Key(name=name) if name in ("y", "s", *self.also):
                return None, [Confirmed(self.tag)]
            case Key(name="esc" | "n"):
                return None, [Cancelled(self.tag)]
            case Click(target=("dialog", "yes")):
                return None, [Confirmed(self.tag)]
            case Click(target=("dialog", "no") | ("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
        return self, []

    def view(self) -> Node:
        return Modal(
            Text(self.question, align="center"),
            Text(""),
            row(
                spacer(),
                Button(self.yes, variant="error" if self.danger else "primary", focused=self.choice == 0,
                       width=max(10, len(self.yes) + 4), id=("dialog", "yes")),
                Button(self.no, focused=self.choice == 1, width=max(10, len(self.no) + 4), id=("dialog", "no")),
                spacer(),
                gap=2,
            ),
            title=self.title,
            title_align="center",
            width=56,
            id="dialog",
        )


@dataclass(frozen=True)
class ChoiceDialog:
    question: str
    options: tuple[str, ...]
    title: str
    tag: Hashable
    body: tuple
    choice: int = 0

    def handle(self, ev: Any):
        n = len(self.options)
        match ev:
            case Key(name="left" | "shift+tab" | "up"):
                return replace(self, choice=(self.choice - 1) % n), []
            case Key(name="right" | "tab" | "down"):
                return replace(self, choice=(self.choice + 1) % n), []
            case Key(name="enter" | " "):
                return None, [Picked(self.tag, self.options[self.choice])]
            case Key(name=d) if d.isdigit() and 1 <= int(d) <= n:
                return None, [Picked(self.tag, self.options[int(d) - 1])]
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Click(target=("dialog-option", int(i))):
                return None, [Picked(self.tag, self.options[i])]
        return self, []

    def view(self) -> Node:
        buttons = [Button(f"{i + 1}. {o}", focused=i == self.choice, id=("dialog-option", i))
                   for i, o in enumerate(self.options)]
        return Modal(
            Text(self.question),
            *self.body,
            Text(""),
            row(*buttons, gap=2),
            Text(""),
            Help([("←/→", "choose"), ("enter", "confirm"), ("1-9", "shortcut"), ("esc", "cancel")], wrap=False),
            title=self.title,
            width=72,
            id="dialog",
        )


@dataclass(frozen=True)
class PromptDialog:
    question: str
    title: str
    field: Field
    placeholder: str
    tag: Hashable

    def handle(self, ev: Any):
        match ev:
            case Key(name="enter"):
                return None, [Prompted(self.tag, self.field.value)]
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Key():
                return replace(self, field=self.field.handle(ev)), []
        return self, []

    def view(self) -> Node:
        return Modal(
            Text(self.question),
            Text(""),
            Input(self.field.value, self.field.cursor, self.placeholder, style="on $bg"),
            Text(""),
            Help([("enter", "confirm"), ("esc", "cancel")], wrap=False),
            title=self.title,
            width=56,
            id="dialog",
        )


@dataclass(frozen=True)
class AlertDialog:
    body: tuple
    title: str
    width: int
    tag: Hashable

    def handle(self, ev: Any):
        match ev:
            case Key() | Click(target=("dialog", "backdrop")):
                return None, [Closed(self.tag)]
        return self, []

    def view(self) -> Node:
        return Modal(*self.body, Text(""), Text("press any key to close", style="$muted", align="right"),
                     title=self.title, width=self.width, id="dialog")


def fuzzy(query: str, text: str) -> int | None:
    """Pontua `text` se contém as letras de `query` em ordem (menor = melhor); None se não contém."""
    if not query:
        return 0
    q, t = query.lower(), text.lower()
    if q in t:
        return t.index(q)
    pos = score = 0
    for ch in q:
        found = t.find(ch, pos)
        if found < 0:
            return None
        score += found - pos
        pos = found + 1
    return 100 + score


@dataclass(frozen=True)
class PaletteDialog:
    items: tuple[tuple[str, str], ...]  # (rótulo, descrição)
    title: str
    tag: Hashable
    field: Field = Field()
    sel: Selection = Selection()
    rows: int = 10

    def _start(self, found: list) -> int:
        sel = min(self.sel.index, max(0, len(found) - 1))
        return max(0, sel - self.rows + 1)

    def matches(self) -> list[tuple[str, str]]:
        scored = [(s, i) for i in self.items if (s := fuzzy(self.field.value, i[0] + " " + i[1])) is not None]
        return [i for _, i in sorted(scored, key=lambda p: p[0])]

    def handle(self, ev: Any):
        found = self.matches()
        match ev:
            case Key(name="enter") if found:
                return None, [Picked(self.tag, found[min(self.sel.index, len(found) - 1)][0])]
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Key(name="up" | "down" | "pgup" | "pgdn"):
                return replace(self, sel=self.sel.resize(len(found)).handle(ev)), []
            case Key():
                field = self.field.handle(ev)
                return replace(self, field=field, sel=Selection(count=len(self.matches()))), []
            case Click(target=("dialog-item", int(i))) if i + self._start(found) < len(found):
                return None, [Picked(self.tag, found[i + self._start(found)][0])]
            case Scroll(delta=d):
                return replace(self, sel=self.sel.resize(len(found)).move(d)), []
            case MouseMove(target=("dialog-item", int(i))):
                return replace(self, sel=self.sel.resize(len(found)).to(i + self._start(found))), []
        return self, []

    def view(self) -> Node:
        found = self.matches()
        sel = min(self.sel.index, max(0, len(found) - 1))
        start = self._start(found)
        width = max((len(lbl) for lbl, _ in found), default=10) + 3
        items = found[start : start + self.rows]
        body = (ListView(items, sel - start, render=lambda i: Text((i[0].ljust(width), "bold"), (i[1], "$muted")),
                         marker=" ", id="dialog-item")
                if items else Text("nothing found", style="$muted"))
        return Modal(
            row(Text("› ", style="$primary"), Input(self.field.value, self.field.cursor, "search…", grow=1)),
            Text(""),
            body,
            title=self.title,
            width=64,
            id="dialog",
        )


@dataclass(frozen=True)
class ThemeDialog:
    tag: Hashable
    before: str
    sel: int

    def _go(self, i: int):
        names = theme_names()
        i = max(0, min(i, len(names) - 1))
        return replace(self, sel=i), ([SetTheme(names[i])] if i != self.sel else [])

    def handle(self, ev: Any):
        names = theme_names()
        match ev:
            case Key(name="up" | "k"):
                return self._go(self.sel - 1)
            case Key(name="down" | "j"):
                return self._go(self.sel + 1)
            case Key(name="enter" | " "):
                return None, [Picked(self.tag, names[self.sel])]
            case Key(name="esc" | "q") | Click(target=("themes", "backdrop")):
                return None, [SetTheme(self.before), Cancelled(self.tag)]
            case MouseMove(target=("themes", int(i))):
                return self._go(i)
            case Click(target=("themes", int(i))):
                dialog, out = self._go(i)
                return None, [*out, Picked(self.tag, names[dialog.sel])]
        return self, []

    def view(self) -> Node:
        return ThemePicker(self.sel, active=self.before)


def alert(*body: Any, title: str = "", width: int = 60, tag: Hashable = "alert") -> OpenDialog:
    """Modal informativo; fecha com qualquer tecla e manda Closed(tag)."""
    return OpenDialog(AlertDialog(tuple(Text(b) if isinstance(b, str) else b for b in body), title, width, tag))


def confirm(question: str, *, title: str = "Confirm", yes: str = "Yes", no: str = "Cancel",
            tag: Hashable = "confirm", danger: bool = False, also: tuple[str, ...] = ()) -> OpenDialog:
    """Pergunta sim/não. Responde com Confirmed(tag) ou Cancelled(tag). `also`: teclas extras que confirmam."""
    return OpenDialog(ConfirmDialog(question, title, yes, no, tag, danger, also))


def choose(question: str, options: Sequence[str], *, title: str = "Choose", tag: Hashable = "choose",
           body: Sequence[Any] = (), default: int = 0) -> OpenDialog:
    """Várias opções em botões. Responde Picked(tag, opção) ou Cancelled(tag)."""
    if not options:
        raise ValueError("choose: passe pelo menos uma opção")
    nodes = tuple(Text(b) if isinstance(b, str) else b for b in body)
    return OpenDialog(ChoiceDialog(question, tuple(options), title, tag, nodes, default))


def prompt(question: str, *, title: str = "", value: str = "", placeholder: str = "",
           tag: Hashable = "prompt") -> OpenDialog:
    return OpenDialog(PromptDialog(question, title or question, Field(value), placeholder, tag))


def palette(items: Sequence[str | tuple[str, str]], *, title: str = "Commands", tag: Hashable = "palette",
            rows: int = 10) -> OpenDialog:
    pairs = tuple((i, "") if isinstance(i, str) else (i[0], i[1]) for i in items)
    return OpenDialog(PaletteDialog(pairs, title, tag, sel=Selection(count=len(pairs)), rows=rows))


def pick_theme(*, tag: Hashable = "theme") -> OpenDialog:
    name = current_theme().name
    return OpenDialog(ThemeDialog(tag, name, theme_names().index(name)))
