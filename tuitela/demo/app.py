"""The demo shell: sidebar, search, command palette, and the open page mounted on its own state.

Each page has its own state and Update (see `page.py`); the shell keeps the states in a tuple, draws the open
page inside a `Scope` and mounts its Update (`update.mount`): the page's keys, timers and footer hints work on
its state. It is the same design that works for an app with several screens.
"""

from __future__ import annotations

from functools import partial
from typing import Any

from .. import (
    App,
    AppKeys,
    Box,
    Change,
    Click,
    Col,
    Dock,
    Field,
    Fit,
    Footer,
    Header,
    Input,
    Key,
    Model,
    Panel,
    Resize,
    Row,
    Scroll,
    Setting,
    SplitPane,
    Text,
    Update,
    Viewport,
    clamp,
    fx,
    look,
    markup,
)
from ..layout.scope import Scope
from ..render.node import Rect, Widget, as_node
from ..render.style import BORDERS, COLOR_MODES
from ..render.theme import THEMES
from ..widget import Node
from .page import GROUPS, Blank, Page, Searched, code_box
from .pages import PAGES

SIDEBAR_RATIO = 0.18  # share of the width the menu starts with
SIDEBAR_LIMITS = (0.12, 0.3)  # how far its divider goes: the menu never takes the room of the page
NARROW_RATIO = 0.3  # the same below WIDE columns, where 18% would cut the page names
NARROW_LIMITS = (0.2, 0.45)
WIDE = 110
CODE_ROWS = 32  # terminal rows from which each page shows its code
FOCUS_KEY = "f6"  # switches between the menu and the page from anywhere
WHEEL_ROWS = 3  # menu lines per wheel step
MENU_STEPS = {"up": -1, "k": -1, "down": 1, "j": 1}
OPEN_KEYS = ("enter", "right", "l", FOCUS_KEY)
TAB_KEYS = ("tab", "shift+tab")
FREE_KEYS = (*TAB_KEYS, "q", "ctrl+p", "ctrl+t")  # keys the menu leaves to the app
BACK_KEYS = ("esc", "left", "h")  # keys the page does not use that go back to the menu
MENU = "nav"  # the focus key of the sidebar
LOOK_KEY = "L"  # the Look dialog: every library-wide setting of `look`, applied at once
LOOK_OPTIONS: dict[str, tuple] = {"theme": tuple(THEMES), "border": tuple(BORDERS), "solid": (),
                                  "colors": COLOR_MODES, **look.choices}  # each row and what it cycles through
LOOK_ROWS = tuple(LOOK_OPTIONS)
LOOK_HELP = {  # the line under the dialog for each row: what it changes
    "theme": "the colors of every page",
    "border": "Panel, Modal, dialogs and boxes",
    "solid": "blocks of color: buttons, checks, switches, header, footer",
    "colors": "how many colors the terminal gets",
    "tabs": "every Tabs left without look=",
    "input": "every Input left without look=",
    "progress": "every Progress left without look=",
    "spinner": "every Spinner left without kind=",
    "grid": "every Table left without grid=",
    "guides": "every Tree left without guides=",
    "paginator": "every Paginator left without kind=",
}


class Demo(Model):
    section: int = 0
    states: tuple = tuple(p.state if p.state is not None else Blank() for p in PAGES)  # each page's state
    searching: bool = False
    query: Field = Field()
    rows: int = 0  # the terminal's height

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
    def page_update(self) -> Update:
        return self.page.update

    @property
    def searchable(self) -> bool:
        return self.page.searchable

    def go(self, section: int) -> Demo:
        return self.set(section=section % len(PAGES), searching=False, query=self.query.clear())


update = Update()
menu = Update()  # the gallery's own keys: from the menu, or from the page when it does not use them


# ---------------------------------------------------------------- palette, help and quit


def help_dialog():
    return fx.alert(
        markup("[bold]Navigation[/]"),
        Text("  ↑/↓ picks the section, enter opens, esc goes back to the menu", style="$muted"),
        Text("  tab walks through the widgets · clicking the menu or the components works too", style="$muted"),
        Text(""),
        markup("[bold]Anywhere[/]"),
        Text("  ctrl+p command palette · ctrl+t theme (with preview)", style="$muted"),
        Text(f"  {LOOK_KEY} the look: theme, borders, solid, tabs, inputs, tables...", style="$muted"),
        Text("  / searches on the Lists and Table pages · f12 saves an SVG of the screen", style="$muted"),
        Text("  ? this help · q quits (asks first)", style="$muted"),
        title="Help",
        width=64,
    )


def go_to(m: Demo, label: str):
    for i, p in enumerate(PAGES):
        if label == f"go to {p.name}":
            return enter_page(m.go(i))
    return menu(m, Key(ACTIONS[label]))


@menu.key("ctrl+p", help="commands")
def open_palette(m: Demo):
    items = [(f"go to {p.name}", f"go to {p.name}", f"{p.group} · {p.about}") for p in PAGES]
    return m, fx.find(items + [(a, a, f"shortcut {k}") for a, k in ACTIONS.items()], title="Commands", on_pick=go_to)


@menu.key("/", help="search", when="searchable")
def search(m: Demo):
    return m.set(searching=True), fx.focus("query")


@menu.key("t")
def theme(m: Demo):
    return m, fx.pick_theme()


@menu.key("?")
def show_help(m: Demo):
    return m, help_dialog()


@menu.key(LOOK_KEY)
def look_settings(m: Demo):
    """Every setting of `look` in one dialog; each change applies at once, so the page behind shows it."""
    now = {**{name: getattr(look, name) for name in LOOK_ROWS if name != "theme"}, "theme": look.theme.name}
    rows = [Setting(name, name.capitalize(), now[name], options=LOOK_OPTIONS[name], help=LOOK_HELP[name])
            for name in LOOK_ROWS]
    return m, fx.settings(rows, title="Look", on_change=look_changed)


def look_changed(m: Demo, change: Change):
    return m, fx.look(**{change.key: change.value})


menu.key("q", help="quit")(fx.quit)  # asks first
menu.key("ctrl+c")(fx.quit)
ACTIONS = {"change theme": "t", "look settings": LOOK_KEY, "help": "?", "quit": "q"}


def quit_question(_m: Demo) -> str:
    return "Quit the gallery?"


# ---------------------------------------------------------------- open page and search


def enter_page(m: Demo):
    """The page's first widget gets the focus (none: the page takes the keys itself)."""
    return m, fx.focus(".".join(str(p) for p in m.path))


def searched(m: Demo, _text: str = ""):
    """Tell the open page the search text changed, so its selection stays on a row that is still shown."""
    return update(m, Searched(m.query.value))


def close_search(m: Demo):
    return m.set(searching=False), fx.focus_back()


def clear_search(m: Demo):
    return close_search(searched(m.set(query=m.query.clear())))


@update.key("down", when="searching")
def leave_search(m: Demo):
    return close_search(m)


@update.on(Resize)
def resized(m: Demo, msg: Resize) -> Demo:
    return m.set(rows=msg.height)


@update.key(FOCUS_KEY, help="menu")
def to_menu(m: Demo):
    return m.set(searching=False), fx.focus(MENU)


update.mount(Demo.path, Demo.page_update)  # the open page: its keys, timers and footer hints on its state
update.mount(menu)


@update.fallback
def back(m: Demo, msg: Any):
    """A key nobody used: esc, ← and h go back to the menu."""
    return to_menu(m) if isinstance(msg, Key) and msg.name in BACK_KEYS else None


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
        return (isinstance(msg, Scroll) and not msg.sideways) or (isinstance(msg, Key) and msg.name not in FREE_KEYS)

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
        return Viewport(Col(*(self._row(item) for item in sidebar_rows())), offset)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._tree().measure(max_w)

    def _render(self, buf, rect: Rect) -> None:
        self._tree().render(buf, rect)


# ---------------------------------------------------------------- view


def page_view(m: Demo):
    """The open page; its widgets' callbacks work on its state (`Scope`)."""
    p = m.page
    body = as_node(p.view(m.state))
    with Col(gap=1, grow=1):
        yield markup(f"[bold $primary]{p.name}[/] [$muted]· {p.about}")
        if p.searchable and (m.searching or m.query.value):
            with Row():
                yield Text("/ ", style="$primary")
                yield Input(m.query, placeholder="search…", on_change=searched, on_submit=close_search,
                            on_cancel=clear_search, grow=1)
        yield Scope(body, m.path, grow=body.grow)
        if m.rows >= CODE_ROWS:  # a short terminal keeps its rows for the page
            yield code_box(p.code)


def shell(m: Demo, ratio: float, limits: tuple[float, float]) -> SplitPane:
    """The menu and the page. Each width keeps its own divider, so the menu stays readable on a narrow terminal."""
    sidebar = Panel(Sidebar(m.section, on_change=Demo.go, on_open=enter_page, on_key=menu), title="tuitela")
    return SplitPane(Box(sidebar, padding=(0, 1, 0, 0)), Box(page_view(m), padding=(0, 0, 0, 1)),
                     ratio=ratio, minimum=limits[0], maximum=limits[1], key=("shell", ratio))


def view(m: Demo):
    header = Header("tuitela", "component gallery", right=look.theme.name, busy=True, clock=True)
    footer = Footer(None, f"{m.section + 1}/{len(PAGES)}")
    with Box(padding=(1, 2), grow=1), Dock(top=header, bottom=footer, gap=1):
        yield Fit({0: partial(shell, m, NARROW_RATIO, NARROW_LIMITS),
                   WIDE: partial(shell, m, SIDEBAR_RATIO, SIDEBAR_LIMITS)})


def main() -> None:
    App(Demo(), update, view, hover=True, keys=AppKeys(screenshot="f12", record="f11"), border="square",
        confirm_quit=quit_question, select=True, focus_events=True, meter=True).run()
