"""O shell do demo: menu lateral, busca, paleta de comandos e o repasse de mensagens para a página aberta.

Cada página tem estado e Update próprios (ver `page.py`); o shell guarda os estados numa tupla e
entrega as mensagens para a página visível. É o mesmo desenho que serve para um app com várias telas.
"""

from __future__ import annotations

from .. import (
    App,
    Box,
    Click,
    Component,
    Confirmed,
    Field,
    Footer,
    Header,
    Input,
    Key,
    Model,
    Panel,
    Picked,
    Scroll,
    Text,
    Update,
    Viewport,
    alert,
    col,
    confirm,
    current_theme,
    every,
    markup,
    palette,
    pick_theme,
    quit,
    row,
    set_at,
)
from ..core.update import UNHANDLED
from .page import GROUPS, Ctx, Page, Tick, code_box
from .pages import PAGES

TICK = 0.08
MAX_EVENTS = 14
SIDEBAR_WIDTH = 22
SIDEBAR_CONTEXT = 10  # linhas mantidas acima do item marcado (o maior grupo tem 8 páginas)
NAV_KEYS = (("↑/↓", "seção"), ("enter", "abre"), ("ctrl+p", "comandos"), ("ctrl+t", "tema"), ("?", "ajuda"),
            ("q", "sai"))
ACTIONS = {"trocar tema": "t", "ajuda": "?", "sair": "q"}


class Demo(Model):
    section: int = 0
    focus: str = "nav"  # "nav" (menu lateral) ou "page" (página aberta)
    frame: int = 0
    states: tuple = tuple(p.state for p in PAGES)  # o estado de cada página, na ordem de PAGES
    searching: bool = False
    query: Field = Field()
    events: tuple[str, ...] = ()

    @property
    def page(self) -> Page:
        return PAGES[self.section]

    @property
    def state(self):
        return self.states[self.section]

    @property
    def typing(self) -> bool:
        """Num campo de texto: teclas como q e t viram texto."""
        return self.focus == "page" and (self.searching or self.page.typing(self.state))

    def ctx(self) -> Ctx:
        return Ctx(self.frame, self.focus == "page", self.query.value, self.events)

    def go(self, section: int, focus: str = "nav") -> Demo:
        return self.set(section=section % len(PAGES), focus=focus, searching=False, query=self.query.clear())


shell = Update()
pages = Update()  # repassa a mensagem para o Update da página aberta (um `mount` por página)


def subscriptions(m: Demo):
    return [every(TICK, Tick()), *m.page.subscriptions(m.state)]


def mount_page(section: int, page: Page) -> None:
    pages.mount(lambda m: m.states[section],
                lambda m, state: m.set(states=set_at(m.states, section, state)),
                page.update,
                when=lambda m: m.section == section)


for _section, _page in enumerate(PAGES):
    mount_page(_section, _page)


# ---------------------------------------------------------------- relógio, paleta e saída


@shell.on(Tick)
def tick(m: Demo):
    result = pages.dispatch(m.set(frame=m.frame + 1), Tick())
    return m.set(frame=m.frame + 1) if result is UNHANDLED else result


def help_dialog():
    return alert(
        markup("[bold]Navegação[/]"),
        Text("  ↑/↓ escolhe a seção, enter abre, esc volta para o menu", style="$muted"),
        Text("  clique no menu ou nos componentes também funciona", style="$muted"),
        Text(""),
        markup("[bold]Em qualquer lugar[/]"),
        Text("  ctrl+p paleta de comandos · ctrl+t tema (com prévia)", style="$muted"),
        Text("  / busca nas páginas Listas e Tabela · f12 salva um SVG da tela", style="$muted"),
        Text("  ? esta ajuda · q sai (pede confirmação) · ctrl+c sai na hora", style="$muted"),
        title="Ajuda",
        width=64,
    )


@shell.key("ctrl+p")
def open_palette(m: Demo):
    items = [(f"ir para {p.name}", f"{p.group} · {p.about}") for p in PAGES]
    return m, palette(items + [(a, f"atalho {k}") for a, k in ACTIONS.items()], title="Comandos", tag="palette")


@shell.on(Picked, tag="palette")
def palette_picked(m: Demo, msg: Picked):
    for i, p in enumerate(PAGES):
        if msg.value == f"ir para {p.name}":
            return m.go(i, "page")
    return global_key(m, Key(ACTIONS[msg.value]))


@shell.on(Confirmed, tag="quit")
def really_quit(m: Demo):
    quit()


def global_key(m: Demo, key: Key):
    match key.name:
        case "t":
            return m, pick_theme()
        case "?":
            return m, help_dialog()
        case "q":
            return m, confirm("Sair da galeria?", title="Sair", yes="Sair", danger=True, tag="quit")
        case "/" if m.page.searchable:
            return m.set(focus="page", searching=True)
    return None


# ---------------------------------------------------------------- busca e menu lateral


@shell.on(Key, when=lambda m: m.searching)
def search_key(m: Demo, key: Key) -> Demo:
    match key.name:
        case "enter" | "down":
            return m.set(searching=False)
        case "esc":
            return m.set(searching=False, query=m.query.clear())
    return m.set(query=m.query.handle(key)) if m.query.handles(key) else m


@shell.on(Click, target=("nav", int))
def nav_click(m: Demo, msg: Click) -> Demo:
    return m.go(msg.target[1])


@shell.on(Key, when=lambda m: m.focus == "nav")
def nav_key(m: Demo, key: Key):
    match key.name:
        case "up" | "k":
            return m.go(m.section - 1)
        case "down" | "j":
            return m.go(m.section + 1)
        case "enter" | "right" | "l" | "tab":
            return m.set(focus="page")
    return global_key(m, key)


# ---------------------------------------------------------------- página aberta


@shell.fallback
def page_message(m: Demo, msg):
    if isinstance(msg, Key) and m.focus != "page":
        return None
    result = pages.dispatch(m, msg)
    if result is not UNHANDLED:
        if isinstance(msg, Click):  # clicar num componente da página dá o foco a ela
            model, *cmd = result if isinstance(result, tuple) else (result,)
            return (model.set(focus="page"), *cmd) if cmd else model.set(focus="page")
        return result
    if isinstance(msg, Key):
        if msg.name == "esc" or (msg.name in ("left", "h") and not m.typing):
            return m.set(focus="nav")
        if not m.typing:
            return global_key(m, msg)
    return None


def update(m: Demo, msg):
    match msg:
        case Key(name=name):
            m = record(m, f"Key({name!r})")
        case Click(x=x, y=y, target=t):
            m = record(m, f"Click({x}, {y}, target={t!r})")
        case Scroll(delta=d, target=t):
            m = record(m, f"Scroll(delta={d}, target={t!r})")
    return shell(m, msg)


def record(m: Demo, event: str) -> Demo:
    return m.set(events=(m.events + (event,))[-MAX_EVENTS:])


# ---------------------------------------------------------------- view


class Sidebar(Component):
    """Menu lateral com as páginas agrupadas por categoria. Cada item é alvo de clique: ("nav", índice)."""

    def __init__(self, section: int, focused: bool, **layout) -> None:
        super().__init__(**layout)
        self.section, self.focused = section, focused

    def build(self):
        selected = "bold $bg on $primary" if self.focused else "bold on $surface"
        rows: list = []
        marked = 0
        for group in GROUPS:
            if rows:
                rows.append(Text(""))
            rows.append(Text(group.upper(), style="$muted"))
            for i, p in enumerate(PAGES):
                if p.group != group:
                    continue
                on = i == self.section
                if on:
                    marked = len(rows)
                label = f" {'›' if on else ' '} {p.name}".ljust(SIDEBAR_WIDTH - 4)
                rows.append(Text(label, style=selected if on else None,
                                 wrap=False, id=("nav", i)))
        # o menu rola junto com a seleção, deixando acima dela linhas suficientes para o título do grupo
        menu = Viewport(col(*rows), max(0, marked - SIDEBAR_CONTEXT), scrollbar=False)
        return Panel(menu, title="tela", focused=self.focused, width=SIDEBAR_WIDTH)


def page_view(m: Demo):
    p = m.page
    head = [markup(f"[bold $primary]{p.name}[/] [$muted]· {p.about}")]
    if p.searchable and (m.searching or m.query.value):
        head.append(row(Text("/ ", style="$primary"), Input(m.query, placeholder="buscar…", focused=m.searching,
                                                             grow=1)))
    return col(*head, p.view(m.state, m.ctx()), code_box(p.code), gap=1, grow=1)


def footer(m: Demo):
    position = f"{m.section + 1}/{len(PAGES)}"
    if m.focus == "nav":
        return Footer(NAV_KEYS, position)
    if m.searching:
        return Footer((("enter", "fecha a busca"), ("esc", "limpa")), position)
    pairs = m.page.update.bindings(m.state)
    if m.page.searchable:
        pairs.append(("/", "busca"))
    tail = (("esc", "menu"),) if m.typing else (("esc", "menu"), ("ctrl+p", "comandos"), ("q", "sai"))
    return Footer(pairs + list(tail), position)


def view(m: Demo):
    header = Header("tela", "galeria de componentes", right=current_theme().name, spinner_frame=m.frame)
    body = row(Sidebar(m.section, m.focus == "nav"), page_view(m), gap=2, grow=1)
    return Box(col(header, body, footer(m), gap=1), padding=(1, 2))


def main() -> None:
    App(Demo(), update, view, subscriptions=subscriptions, hover=True, screenshot_key="f12", theme_key="ctrl+t",
        border="square").run()
