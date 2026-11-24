"""The demo shell: sidebar, search, command palette and message routing to the open page.

Each page has its own state and Update (see `page.py`); the shell keeps the states in a tuple, draws the open
page inside a `Scope` (its widgets' callbacks work on the page state) and hands it the keys no widget took.
It is the same design that works for an app with several screens.
"""

from __future__ import annotations

from typing import Any

from .. import (
    App,
    Box,
    Click,
    Field,
    FocusIn,
    FocusOut,
    Footer,
    Header,
    Input,
    Key,
    Model,
    Node,
    Padding,
    Panel,
    Scroll,
    SplitPane,
    Text,
    Update,
    Viewport,
    alert,
    clamp,
    col,
    confirm,
    current_theme,
    focus,
    markup,
    palette,
    pick_theme,
    quit,
    row,
    set_at,
)
from ..core.routing import is_cmd
from ..core.update import UNHANDLED, Timer, condition
from ..layout.scope import Scope, Scoped, scope_cmd
from ..render.node import Rect, Widget
from .page import GROUPS, Blank, Ctx, Page, Searched, code_box
from .pages import PAGES

MAX_EVENTS = 14
SIDEBAR_RATIO = 0.18  # share of the width the menu starts with
FOCUS_KEY = "f6"  # switches between the menu and the page from anywhere
WHEEL_ROWS = 3  # menu lines per wheel step
MENU_STEPS = {"up": -1, "k": -1, "down": 1, "j": 1}
OPEN_KEYS = ("enter", "right", "l", FOCUS_KEY)
TAB_KEYS = ("tab", "shift+tab")
MENU = "nav"  # the focus key of the sidebar


class Demo(Model):
    section: int = 0
    states: tuple = tuple(p.state if p.state is not None else Blank() for p in PAGES)  # each page's state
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
    def path(self) -> tuple:
        """Where the open page's state lives in this model."""
        return ("states", self.section)

    @property
    def typing(self) -> bool:
        """In a text field: keys like q and t become text."""
        check = condition(self.page.typing)
        return self.searching or (check is not None and bool(check(self.state)))

    def ctx(self) -> Ctx:
        return Ctx(self.query.value, self.events)

    def go(self, section: int) -> Demo:
        return self.set(section=section % len(PAGES), searching=False, query=self.query.clear())


def in_page(m: Demo, result: Any) -> Any:
    """What a page handler returned (its state, or (state, cmd)), put back in the shell's model."""
    if isinstance(result, tuple) and len(result) == 2 and is_cmd(result[1]):
        state, cmd = result
        return m.set(states=set_at(m.states, m.section, state)), scope_cmd(cmd, m.path)
    return m.set(states=set_at(m.states, m.section, result))


class Shell(Update):
    """The gallery's Update: it records the latest events, and the open page's timers and shortcuts work on the
    page state (they show in the footer too)."""

    def dispatch(self, model: Any, msg: Any) -> Any:
        recorded = record(model, msg)
        result = super().dispatch(recorded, msg)
        return recorded if result is UNHANDLED and recorded is not model else result

    def timers(self, model: Any) -> list[Timer]:
        page = [Timer(t.seconds, Scoped(t.fn, model.path), None) for t in model.page.update.timers(model.state)]
        return [*super().timers(model), *page]

    def bindings(self, model: Any = None) -> list[tuple[str, str]]:
        if model is None:
            return super().bindings()
        pairs = model.page.update.bindings(model.state) + super().bindings(model)
        if model.page.searchable:
            pairs.append(("/", "search"))
        return pairs if model.typing else [*pairs, ("ctrl+p", "commands"), ("q", "quit")]


update = Shell()
menu = Update()  # the gallery's own keys: from the menu, or from the page when it does not use them


# ---------------------------------------------------------------- palette, help and quit


def help_dialog():
    return alert(
        markup("[bold]Navigation[/]"),
        Text("  ↑/↓ picks the section, enter opens, esc goes back to the menu", style="$muted"),
        Text("  tab walks through the widgets · clicking the menu or the components works too", style="$muted"),
        Text(""),
        markup("[bold]Anywhere[/]"),
        Text("  ctrl+p command palette · ctrl+t theme (with preview)", style="$muted"),
        Text("  / searches on the Lists and Table pages · f12 saves an SVG of the screen", style="$muted"),
        Text("  ? this help · q quits (asks first)", style="$muted"),
        title="Help",
        width=64,
    )


def go_to(m: Demo, label: str):
    for i, p in enumerate(PAGES):
        if label == f"go to {p.name}":
            return enter_page(m.go(i))
    return run_menu(m, Key(ACTIONS[label]))


@menu.key("ctrl+p", help="commands")
def open_palette(m: Demo):
    items = [(f"go to {p.name}", f"{p.group} · {p.about}") for p in PAGES]
    return m, palette(items + [(a, f"shortcut {k}") for a, k in ACTIONS.items()], title="Commands", on_pick=go_to)


@menu.key("t")
def theme(m: Demo):
    return m, pick_theme()


@menu.key("?")
def show_help(m: Demo):
    return m, help_dialog()


@menu.key("q")
def ask_quit(m: Demo):
    return m, confirm("Quit the gallery?", title="Quit", yes="Quit", danger=True, on_yes=quit, also=("ctrl+c", "q"))


@menu.key("/")
def search(m: Demo):
    if not m.page.searchable:
        return None
    return m.set(searching=True), focus("query")


ACTIONS = {"change theme": "t", "help": "?", "quit": "q"}


def run_menu(m: Demo, key: Key):
    result = menu.dispatch(m, key)
    return None if result is UNHANDLED else result


# ---------------------------------------------------------------- menu and search


def menu_key(m: Demo, key: Key):
    """A key the menu does not use itself, while it has the focus."""
    found = run_menu(m, key)
    return m if found is None else found


def enter_page(m: Demo):
    """The page's first widget gets the focus (none: the page takes the keys itself)."""
    return m, focus(".".join(str(p) for p in m.path))


def searched(m: Demo, _text: str = "") -> Demo:
    """Tell the open page the search text changed, so its selection stays on a row that is still shown."""
    result = m.page.update.dispatch(m.state, Searched(m.query.value))
    return m if result is UNHANDLED else in_page(m, result)


def close_search(m: Demo):
    return enter_page(m.set(searching=False))


def clear_search(m: Demo):
    return close_search(searched(m.set(query=m.query.clear())))


@update.key("down", when="searching")
def leave_search(m: Demo):
    return close_search(m)


@update.key(FOCUS_KEY, help="menu")
def to_menu(m: Demo):
    return m.set(searching=False), focus(MENU)


# ---------------------------------------------------------------- open page


@update.fallback
def page_message(m: Demo, msg):
    result = m.page.update.dispatch(m.state, msg)
    if result is not UNHANDLED:
        return in_page(m, result)
    if not isinstance(msg, Key):
        return None
    if msg.name == "esc" or (msg.name in ("left", "h") and not m.typing):
        return to_menu(m)
    return m if m.typing else run_menu(m, msg)


def record(m: Demo, msg: Any) -> Demo:
    match msg:
        case Key(name=name):
            event = f"Key({name!r})"
        case Click(x=x, y=y, target=t):
            event = f"Click({x}, {y}, target={t!r})"
        case Scroll(delta=d, target=t):
            event = f"Scroll(delta={d}, target={t!r})"
        case FocusIn() | FocusOut():
            event = f"{type(msg).__name__}()  (the terminal window gained or lost focus)"
        case _:
            return m
    return m.set(events=(m.events + (event,))[-MAX_EVENTS:])


# ---------------------------------------------------------------- sidebar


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
SIDEBAR_CONTEXT = max(sum(p.group == g for p in PAGES) for g in GROUPS)  # lines kept above the marked item: its
# group title stays in view


def sidebar_offset(section: int) -> int:
    """Where the menu scrolls to follow the selected page, keeping lines above it for the group title."""
    return max(0, sidebar_rows().index(section) - SIDEBAR_CONTEXT)


class MenuScroll(Model):
    """How far the wheel scrolled the menu (None: it follows the open page). The App keeps it."""

    offset: int | None = None
    hints = (("↑/↓", "section"), ("enter", "open"))


class Sidebar(Widget):
    """The pages grouped by category: ↑/↓ or a click change the page (`on_change(model, section)`), enter
    opens it (`on_open`), other keys go to `on_key(model, key)`. Each row is the click target ("nav", index)."""

    __slots__ = ("section",)

    def __init__(self, section: int, *, on_change=None, on_open=None, on_key=None, **layout) -> None:
        super().__init__(state=MenuScroll(), key=MENU, on={"change": on_change, "open": on_open, "key": on_key},
                         **layout)
        self.section = section

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return isinstance(msg.target, tuple) and msg.target[:1] == ("nav",)
        return isinstance(msg, Scroll) or (isinstance(msg, Key) and msg.name not in TAB_KEYS)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        if isinstance(msg, Scroll):
            start = sidebar_offset(self.section) if self.state.offset is None else self.state.offset
            return MenuScroll(clamp(start + msg.delta * WHEEL_ROWS, 0, SIDEBAR_ROWS - 1)), ()
        if isinstance(msg, Click):
            return MenuScroll(), (("change", msg.target[1]),)
        if msg.name in MENU_STEPS:
            return MenuScroll(), (("change", (self.section + MENU_STEPS[msg.name]) % len(PAGES)),)
        return self.state, ((("open", self.section),) if msg.name in OPEN_KEYS else (("key", msg),))

    def _row(self, item: int | str | None) -> Node:
        if item is None:
            return Text("")
        if isinstance(item, str):
            return Text(item.upper(), style="$muted")
        on = item == self.section
        selected = "bold $bg on $primary" if self.focused else "bold on $surface"
        label = Text(f" {'›' if on else ' '} {PAGES[item].name}", wrap=False)
        return Box(label, style=selected if on else None, id=("nav", item))  # the whole row is the target

    def _tree(self) -> Node:
        offset = sidebar_offset(self.section) if self.state.offset is None else self.state.offset
        return Viewport(col(*(self._row(item) for item in sidebar_rows())), offset)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._tree().measure(max_w)

    def _render(self, buf, rect: Rect) -> None:
        self._tree().render(buf, rect)


# ---------------------------------------------------------------- view


def page_view(m: Demo):
    """The open page; its widgets' callbacks work on its state (`Scope`)."""
    p = m.page
    head = [markup(f"[bold $primary]{p.name}[/] [$muted]· {p.about}")]
    if p.searchable and (m.searching or m.query.value):
        head.append(row(Text("/ ", style="$primary"),
                        Input(m.query, placeholder="search…", on_change=searched, on_submit=close_search,
                              on_cancel=clear_search, grow=1)))
    body = p.view(m.state, m.ctx())
    return col(*head, Scope(body, m.path, grow=body.grow), code_box(p.code), gap=1, grow=1)


def view(m: Demo):
    header = Header("tuitela", "component gallery", right=current_theme().name, busy=True, clock=True)
    sidebar = Panel(Sidebar(m.section, on_change=Demo.go, on_open=enter_page, on_key=menu_key), title="tuitela")
    body = SplitPane(Padding(sidebar, (0, 1, 0, 0)), Padding(page_view(m), (0, 0, 0, 1)),
                     ratio=SIDEBAR_RATIO, key="shell", grow=1)
    return Box(col(header, body, Footer(None, f"{m.section + 1}/{len(PAGES)}"), gap=1), padding=(1, 2))


def main() -> None:
    App(Demo(), update, view, hover=True, screenshot_key="f12", border="square",
        select=True, record_key="f11", focus_events=True, quit_key=None).run()
