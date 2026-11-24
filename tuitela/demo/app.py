"""The demo shell: sidebar, search, command palette and message routing to the open page.

Each page has its own state and Update (see `page.py`); the shell keeps the states in a tuple and
hands messages to the visible page. It is the same design that works for an app with several screens.
"""

from __future__ import annotations

from .. import (
    App,
    Box,
    Click,
    Component,
    Confirmed,
    Field,
    FocusIn,
    FocusOut,
    Footer,
    Header,
    Input,
    Key,
    Model,
    MouseMove,
    Node,
    Padding,
    Panel,
    Picked,
    Release,
    Scroll,
    SplitPane,
    SplitState,
    Text,
    Update,
    Viewport,
    WorkCancelled,
    WorkDone,
    WorkFailed,
    WorkProgress,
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
from .page import GROUPS, Ctx, Page, Searched, Tick, code_box
from .pages import PAGES

TICK = 0.08
MAX_EVENTS = 14
SIDEBAR_CONTEXT = 10  # lines kept above the marked item (the largest group has 8 pages)
SIDEBAR_RATIO = 0.18  # share of the width the menu starts with
FOCUS_KEY = "f6"  # switches between the menu and the page from anywhere
WHEEL_ROWS = 3  # menu lines per wheel step
NAV_KEYS = (("↑/↓", "section"), ("enter", "open"), (FOCUS_KEY, "page"), ("ctrl+p", "commands"), ("ctrl+t", "theme"),
            ("?", "help"), ("q", "quit"))
ACTIONS = {"change theme": "t", "help": "?", "quit": "q"}


class Demo(Model):
    section: int = 0
    focus: str = "nav"  # "nav" (sidebar) or "page" (open page)
    frame: int = 0
    states: tuple = tuple(p.state for p in PAGES)  # each page's state, in PAGES order
    searching: bool = False
    query: Field = Field()
    events: tuple[str, ...] = ()
    nav_scroll: int | None = None  # sidebar scrolled by the wheel; None: it follows the selected page
    split: SplitState = SplitState(ratio=SIDEBAR_RATIO, id="shell")  # drag the divider to resize the menu

    @property
    def page(self) -> Page:
        return PAGES[self.section]

    @property
    def state(self):
        return self.states[self.section]

    @property
    def typing(self) -> bool:
        """In a text field: keys like q and t become text."""
        return self.focus == "page" and (self.searching or self.page.typing(self.state))

    def ctx(self) -> Ctx:
        return Ctx(self.frame, self.focus == "page", self.query.value, self.events)

    def go(self, section: int, focus: str = "nav") -> Demo:
        return self.set(section=section % len(PAGES), focus=focus, searching=False, query=self.query.clear(),
                        nav_scroll=None)


shell = Update()
pages = Update()  # forwards the message to the open page's Update (one `mount` per page)


def subscriptions(m: Demo):
    return [every(TICK, Tick()), *m.page.subscriptions(m.state)]


WORK_MESSAGES = (WorkProgress, WorkDone, WorkFailed, WorkCancelled)


@pages.on(WORK_MESSAGES)
def background_work(m: Demo, msg):
    """Workers belong to the app: their messages reach the page that started them even when it is not open."""
    for section, page in enumerate(PAGES):
        if not page.background or section == m.section:
            continue
        state = page.update.dispatch(m.states[section], msg)
        if state is not UNHANDLED:
            return m.set(states=set_at(m.states, section, state))
    return None


def mount_page(section: int, page: Page) -> None:
    pages.mount(lambda m: m.states[section],
                lambda m, state: m.set(states=set_at(m.states, section, state)),
                page.update,
                when=lambda m: m.section == section)


for _section, _page in enumerate(PAGES):
    mount_page(_section, _page)


# ---------------------------------------------------------------- clock, palette and quit


@shell.on(Tick)
def tick(m: Demo):
    result = pages.dispatch(m.set(frame=m.frame + 1), Tick())
    return m.set(frame=m.frame + 1) if result is UNHANDLED else result


def help_dialog():
    return alert(
        markup("[bold]Navigation[/]"),
        Text("  ↑/↓ picks the section, enter opens, esc goes back to the menu", style="$muted"),
        Text("  clicking the menu or the components works too", style="$muted"),
        Text(""),
        markup("[bold]Anywhere[/]"),
        Text("  ctrl+p command palette · ctrl+t theme (with preview)", style="$muted"),
        Text("  / searches on the Lists and Table pages · f12 saves an SVG of the screen", style="$muted"),
        Text("  ? this help · q quits (asks first) · ctrl+c quits right away", style="$muted"),
        title="Help",
        width=64,
    )


@shell.key("ctrl+p")
def open_palette(m: Demo):
    items = [(f"go to {p.name}", f"{p.group} · {p.about}") for p in PAGES]
    return m, palette(items + [(a, f"shortcut {k}") for a, k in ACTIONS.items()], title="Commands", tag="palette")


@shell.on(Picked, tag="palette")
def palette_picked(m: Demo, msg: Picked):
    for i, p in enumerate(PAGES):
        if msg.value == f"go to {p.name}":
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
            return m, confirm("Quit the gallery?", title="Quit", yes="Quit", danger=True, tag="quit")
        case "/" if m.page.searchable:
            return m.set(focus="page", searching=True)
    return None


# ---------------------------------------------------------------- search and sidebar


@shell.on(Key, when=lambda m: m.searching)
def search_key(m: Demo, key: Key) -> Demo:
    match key.name:
        case "enter" | "down":
            return m.set(searching=False)
        case "esc":
            return searched(m.set(searching=False, query=m.query.clear()))
    return searched(m.set(query=m.query.handle(key))) if m.query.handles(key) else m


def searched(m: Demo) -> Demo:
    """Tell the open page the search text changed, so its selection stays on a row that is still shown."""
    result = pages.dispatch(m, Searched(m.query.value))
    return m if result is UNHANDLED else result


@shell.on((Click, MouseMove, Release), when=lambda m: True)
def resize_menu(m: Demo, msg):
    """Dragging the divider between the menu and the page resizes the menu (mouse only: the pages own ctrl+←/→)."""
    return m.set(split=m.split.handle(msg)) if m.split.handles(msg) else None


@shell.key(FOCUS_KEY)
def switch_focus(m: Demo) -> Demo:
    """Jump between the menu and the page from anywhere, even when the page keeps esc and the arrows."""
    return m.set(focus="page" if m.focus == "nav" else "nav", searching=False)


@shell.on(Scroll, target=lambda t: t == "sidebar" or (isinstance(t, tuple) and t[:1] == ("nav",)))
def scroll_nav(m: Demo, msg: Scroll) -> Demo:
    """The wheel over the menu scrolls it without changing the open page."""
    start = sidebar_offset(m.section) if m.nav_scroll is None else m.nav_scroll
    return m.set(nav_scroll=max(0, min(SIDEBAR_ROWS - 1, start + msg.delta * WHEEL_ROWS)))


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


# ---------------------------------------------------------------- open page


@shell.fallback
def page_message(m: Demo, msg):
    if isinstance(msg, Key) and m.focus != "page":
        return None
    result = pages.dispatch(m, msg)
    if result is not UNHANDLED:
        if isinstance(msg, Click):  # clicking a component on the page gives it the focus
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
        case FocusIn() | FocusOut():
            m = record(m, f"{type(msg).__name__}()  (the terminal window gained or lost focus)")
    return shell(m, msg)


def record(m: Demo, event: str) -> Demo:
    return m.set(events=(m.events + (event,))[-MAX_EVENTS:])


# ---------------------------------------------------------------- view


def sidebar_rows() -> list[int | str | None]:
    """The lines of the menu, top to bottom: a group title (str), a page index (int) or a blank line (None)."""
    rows: list[int | str | None] = []
    for group in GROUPS:
        if rows:
            rows.append(None)
        rows.append(group)
        rows += [i for i, p in enumerate(PAGES) if p.group == group]
    return rows


SIDEBAR_ROWS = len(sidebar_rows())


def sidebar_offset(section: int) -> int:
    """Where the menu scrolls to follow the selected page, keeping lines above it for the group title."""
    return max(0, sidebar_rows().index(section) - SIDEBAR_CONTEXT)


class Sidebar(Component):
    """Sidebar with the pages grouped by category. Each item is a click target: ("nav", index)."""

    def __init__(self, section: int, focused: bool, scroll: int | None = None, **layout) -> None:
        super().__init__(**layout)
        self.section, self.focused, self.scroll = section, focused, scroll

    def _row(self, item: int | str | None) -> Node:
        if item is None:
            return Text("")
        if isinstance(item, str):
            return Text(item.upper(), style="$muted")
        on = item == self.section
        selected = "bold $bg on $primary" if self.focused else "bold on $surface"
        label = Text(f" {'›' if on else ' '} {PAGES[item].name}", wrap=False)
        return Box(label, style=selected if on else None, id=("nav", item))  # the whole row is the target

    def build(self):
        offset = sidebar_offset(self.section) if self.scroll is None else self.scroll
        menu = Viewport(col(*(self._row(item) for item in sidebar_rows())), offset, id="sidebar")
        return Panel(menu, title="tuitela", focused=self.focused)


def page_view(m: Demo):
    p = m.page
    head = [markup(f"[bold $primary]{p.name}[/] [$muted]· {p.about}")]
    if p.searchable and (m.searching or m.query.value):
        head.append(row(Text("/ ", style="$primary"), Input(m.query, placeholder="search…", focused=m.searching,
                                                             grow=1)))
    return col(*head, p.view(m.state, m.ctx()), code_box(p.code), gap=1, grow=1)


def footer(m: Demo):
    position = f"{m.section + 1}/{len(PAGES)}"
    if m.focus == "nav":
        return Footer(NAV_KEYS, position)
    if m.searching:
        return Footer((("enter", "close search"), ("esc", "clear")), position)
    pairs = m.page.update.bindings(m.state)
    if m.page.searchable:
        pairs.append(("/", "search"))
    menu = (FOCUS_KEY, "menu")  # always works; esc also does when the page has no use for it
    tail = (menu,) if m.typing else (menu, ("ctrl+p", "commands"), ("q", "quit"))
    return Footer(pairs + list(tail), position)


def view(m: Demo):
    header = Header("tuitela", "component gallery", right=current_theme().name, spinner_frame=m.frame, clock=True)
    body = SplitPane(Sidebar(m.section, m.focus == "nav", m.nav_scroll), Padding(page_view(m), (0, 0, 0, 1)),
                     ratio=m.split.ratio, dragging=m.split.dragging, id="shell", grow=1)
    return Box(col(header, body, footer(m), gap=1), padding=(1, 2))


def main() -> None:
    App(Demo(), update, view, subscriptions=subscriptions, hover=True, screenshot_key="f12", theme_key="ctrl+t",
        border="square", select=True, record_key="f11", focus_events=True).run()
