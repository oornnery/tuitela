"""A tela do chat: boas-vindas, conversa, status, campo de texto, popup e rodapé."""

from __future__ import annotations

from tela import (
    Box,
    Collapsible,
    Footer,
    Input,
    ListView,
    Markdown,
    Overlay,
    Panel,
    Style,
    Text,
    Viewport,
    col,
    layers,
    markup,
    row,
)

from ..agent.config import ROOT
from .commands import MenuItem, menu_items
from .config import BULLET, LOGO, MENU_ROWS, RESULT, SPINNER, THINK_PREVIEW, TICK
from .mentions import MENTIONED
from .state import Chat, Entry

FOOTER_KEYS = (("enter", "envia"), ("esc", "interrompe"), ("pgup/pgdn", "rola"), ("/", "comandos"),
               ("@", "arquivo"), ("?", "ajuda"), ("ctrl+c", "sai"))
# rodapé (1) + espaço (1) + caixa do campo (3) + padding de baixo (1): o popup fica logo acima do campo
POPUP_BOTTOM = 6


def welcome(m: Chat):
    return Panel(
        markup(f"[bold $secondary]{LOGO}[/] Bem-vindo ao [bold]tela chat[/]!"),
        Text(""),
        markup("  [$muted]digite[/] / [$muted]para ver os comandos e[/] ? [$muted]para a ajuda"),
        Text(f"  modelo: {m.model_name} · pensamento: {m.effort} · permissões: {m.mode}", style="$muted"),
        Text(f"  pasta:  {ROOT}", style="$muted"),
        border_style="$secondary",
        padding=(0, 1),
        width=80,
    )


def thinking_view(e: Entry, i: int, live: bool):
    """Enquanto pensa: as últimas linhas. Depois: recolhido; clique (ou ctrl+o no mais recente) abre."""
    lines = e.text.strip().split("\n")
    if live:
        body = Text("\n".join(lines[-THINK_PREVIEW:]), style="italic $muted")
        return Collapsible(Text("Pensando…", style="italic $muted"), body, open=True)
    return Collapsible(Text("Pensamento", style="italic $muted"), Text(e.text.strip(), style="italic $muted"),
                       open=e.open, summary=f"{len(lines)} linhas · clique para ver", id=("entry", i))


def user_view(e: Entry):
    parts, pos = [("> ", "$muted")], 0
    for mt in MENTIONED.finditer(e.text):
        parts += [e.text[pos : mt.start()], (mt.group(0), "$secondary")]
        pos = mt.end()
    return Box(Text(*parts, e.text[pos:]), style="on $surface", padding=(0, 1))


def tool_view(e: Entry):
    call = Text((f"{BULLET} ", "$success"), (e.text, "bold"), (f"({e.detail.split(chr(10))[0]})", "$muted"))
    results = [r for r in e.detail.split("\n")[1:] if r]
    if not results:
        return call
    return col(call, *(Text((f"  {RESULT} ", "$muted"), (r, "$muted")) for r in results))


def entry_view(e: Entry, i: int = 0, live: bool = False):
    match e.role:
        case "user":
            return user_view(e)
        case "thinking":
            return thinking_view(e, i, live)
        case "read":
            return Text((f"{BULLET} ", "$success"), ("Leu ", "bold"), (e.text, "$secondary"),
                        (f"  ({e.detail})", "$muted"))
        case "assistant":
            return row(Text(f"{BULLET} ", style="$fg"), Markdown(e.text, grow=1))
        case "info":
            return row(Text(f"  {RESULT} ", style="$muted"), Markdown(e.text, grow=1))
        case "tool":
            return tool_view(e)
        case _:
            return Text((f"{BULLET} ", "$error"), (e.text, "$error"))


def status(m: Chat):
    if not m.busy:
        return None
    secs = (m.frame - m.started) * TICK
    doing = "Esperando você…" if m.asks else "Pensando…"
    return row(
        Text(SPINNER[m.frame % len(SPINNER)], style="$secondary"),
        Text(f" {doing} ", style="$secondary"),
        Text(f"({secs:.0f}s · esc para interromper)", style="$muted"),
    )


def menu_popup(m: Chat, items: list[MenuItem]):
    """Popup de / ou @ flutuando logo acima do campo de texto."""
    files = items[0].file is not None
    width = max(len(i.label) for i in items) + 3
    if files:
        width = min(width, 60)
    sel = min(m.menu, len(items) - 1)
    start = max(0, sel - MENU_ROWS + 1)
    menu = ListView(
        items[start : start + MENU_ROWS],
        sel - start,
        render=lambda i: Text((i.label.ljust(width), "bold"), (i.help, "$muted")),
        selected_style=Style(fg="$bg", bg="$primary", bold=True),
        marker=" ",
    )
    extra = 6 if files else max(len(i.help) for i in items) + 6  # cabe a descrição mais longa
    popup = Panel(menu, style="on $surface", border_style="$border", padding=0, width=min(80, width + extra))
    return Overlay(popup, align="left", valign="bottom", margin=(0, 0, POPUP_BOTTOM, 2))


def view(m: Chat):
    last = len(m.entries) - 1
    entries = [entry_view(e, i, live=m.busy and i == last) for i, e in enumerate(m.entries)]
    log = Viewport(col(welcome(m), *entries, gap=1), m.scroll, anchor="bottom", grow=1)
    prompt = Panel(
        row(Text("> ", style="$muted"), Input(m.draft, placeholder="pergunte algo…", focused=not m.busy, grow=1)),
        border_style="$border",
        padding=(0, 1),
    )
    i, o = m.tokens
    footer = Footer(FOOTER_KEYS, f"↑ {i} ↓ {o} tokens" if i or o else None)
    main = Box(col(*(p for p in (log, status(m), prompt, footer) if p is not None), gap=1), padding=(1, 2))
    items = menu_items(m)
    return layers(main, menu_popup(m, items) if items else None)
