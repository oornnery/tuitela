"""The demo shell: header, sidebar, search, command palette, and the open page mounted on its own state.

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
    Breadcrumbs,
    Change,
    Click,
    Clickable,
    Clock,
    Col,
    Dock,
    Field,
    Fit,
    Footer,
    Input,
    Key,
    ListGroup,
    Menu,
    Model,
    Panel,
    Resize,
    Row,
    Rule,
    Scroll,
    Setting,
    Spacer,
    Spinner,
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

SIDEBAR_RATIO = 0.2  # share of the width the menu starts with
SIDEBAR_LIMITS = (0.12, 0.3)  # how far its divider goes: the menu never takes the room of the page
NARROW_RATIO = 0.3  # the same below WIDE columns, where that would cut the page names
NARROW_LIMITS = (0.2, 0.45)
WIDE = 110
SEARCH = 28  # columns of the search field
TOOLBAR_SEARCH = 72  # columns from which the toolbar over the page has the search field, then the theme and the clock
TOOLBAR_THEME = 88
TOOLBAR_CLOCK = 104
PINNED_ROWS = 28  # terminal rows from which the gallery has its menu bar, and the menu its brand and actions
PAGER_ROWS = 42  # and from which the previous and next pages are under it (at 120 columns no code is cut)
CODE_ROWS = 32  # terminal rows from which each page shows its code
FOCUS_KEY = "f6"  # switches between the menu and the page from anywhere
WHEEL_ROWS = 3  # menu lines per wheel step
MENU_STEPS = {"up": -1, "k": -1, "down": 1, "j": 1}
OPEN_KEYS = ("enter", "right", "l", FOCUS_KEY)
TAB_KEYS = ("tab", "shift+tab")
FREE_KEYS = (*TAB_KEYS, "q", "ctrl+p", "ctrl+t")  # keys the menu leaves to the app
BACK_KEYS = ("esc", "left", "h")  # keys the page does not use that go back to the menu
GROUP_ICONS = {"Basics": "■", "Input": "◉", "Data": "≡", "Visual": "◔", "App": "❖"}
BIG_ICONS = {  # 5 by 4 pixels, two in each cell
    "Basics": ("█▀█▀█", "█▄█▄█"),
    "Input": ("▀▀▄▀▀", "▄▄▀▄▄"),
    "Data": ("▀ ▀▀▀", "▀ ▀▀▀"),
    "Visual": ("  ▄ █", "█ █ █"),
    "App": ("█████", "█▄▄▄█"),
    "Theme": ("▄█▀▀▄", "▀█▄▄▀"),
    "Look": ("▄▄█▄▄", "▄▀▀▀▄"),
    "Help": (" ▀▀█ ", "  ▄  "),
}
ICON_SIZES = ("large", "small")  # of the folded menu
BIG_ROWS = 20  # terminal rows from which the folded menu has room for the large icons of the groups
BIG_ACTION_ROWS = 32  # and from which for those of its actions too
MARK = "▀▀█▀▀\n  █  "  # a T
RAIL = 9  # columns of the folded menu: an icon with its margins and the border
MENU = "nav"  # the focus key of the sidebar
SHOT_KEY = "f12"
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
    sidebar: bool = True  # False: folded to its icons
    icons: str = ICON_SIZES[0]  # the size of those icons
    behind: tuple[int, ...] = ()  # the pages opened before this one, the last one at the end
    ahead: tuple[int, ...] = ()  # the pages `back` left, the next one at the end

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

    def walk(self, section: int) -> Demo:
        """Another page in place of this one: moving through the menu leaves no trail."""
        return self.set(section=section % len(PAGES), searching=False, query=self.query.clear())

    def go(self, section: int) -> Demo:
        """Open a page; `back` returns to this one."""
        if section == self.section:
            return self
        return self.walk(section).set(behind=(*self.behind, self.section), ahead=())


update = Update()
menu = Update()  # the gallery's own keys: from the menu, or from the page when it does not use them


# ---------------------------------------------------------------- history and sidebar


@menu.key("alt+left")
def back(m: Demo) -> Demo:
    if not m.behind:
        return m
    return m.walk(m.behind[-1]).set(behind=m.behind[:-1], ahead=(*m.ahead, m.section))


@menu.key("alt+right")
def forward(m: Demo) -> Demo:
    if not m.ahead:
        return m
    return m.walk(m.ahead[-1]).set(behind=(*m.behind, m.section), ahead=m.ahead[:-1])


@menu.key("alt+up")
def previous_page(m: Demo) -> Demo:
    return m.go(max(0, m.section - 1))


@menu.key("alt+down")
def next_page(m: Demo) -> Demo:
    return m.go(min(len(PAGES) - 1, m.section + 1))


@menu.key("ctrl+b")
def toggle_sidebar(m: Demo):
    """Fold the menu to its icons, and the page gets the focus; or open it, with the focus."""
    return enter_page(m.set(sidebar=False)) if m.sidebar else to_menu(m)


# ---------------------------------------------------------------- palette, help and quit


def help_dialog():
    return fx.alert(
        markup("[bold]Navigation[/]"),
        Text("  ↑/↓ picks the section, enter opens, esc goes back to the menu", style="$muted"),
        Text("  tab walks through the widgets · clicking the menu or the components works too", style="$muted"),
        Text(""),
        markup("[bold]Anywhere[/]"),
        Text("  ctrl+p finds a page or a command · ctrl+t theme (with preview)", style="$muted"),
        Text("  ctrl+b folds the menu · alt+← and alt+→ go back and forward", style="$muted"),
        Text("  alt+↑ and alt+↓ open the previous and the next page", style="$muted"),
        Text(f"  {LOOK_KEY} the look: theme, borders, solid, tabs, inputs, tables...", style="$muted"),
        Text("  / searches on the Lists and Table pages · f12 saves an SVG of the screen", style="$muted"),
        Text("  ? this help · q quits (asks first)", style="$muted"),
        title="Help",
        width=64,
    )


def run(m: Demo, picked: int | str):
    """What was picked in the palette: a page (its index) or an action (its key)."""
    return enter_page(m.go(picked)) if isinstance(picked, int) else menu(m, Key(picked))


@menu.key("ctrl+p", help="commands")
def open_palette(m: Demo):
    items: list[Any] = []
    for group in GROUPS:
        items += [ListGroup(group), *((p.name, i, p.about) for i, p in enumerate(PAGES) if p.group == group)]
    items += [ListGroup("Actions"), *((name, key, key) for name, key in ACTIONS.items())]
    return m, fx.find(items, title="Commands", on_pick=run)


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
    rows.append(Setting("icons", "Icons", m.icons, options=ICON_SIZES, help="the menu of this gallery, folded"))
    return m, fx.settings(rows, title="Look", on_change=look_changed)


def look_changed(m: Demo, change: Change):
    if change.key == "icons":  # the gallery's own, not a setting of the library
        return m.set(icons=change.value)
    return m, fx.look(**{change.key: change.value})


menu.key("q", help="quit")(fx.quit)  # asks first
menu.key("ctrl+c")(fx.quit)
ACTIONS = {"Theme": "t", "Look": LOOK_KEY, "Fold the menu": "ctrl+b", "Help": "?", "Quit": "q"}
PINNED = {"Theme": "◐", "Look": "✦", "Help": "?"}  # the actions at the bottom of the menu, with their icons
BAR = (("File", (("Open a page…", "ctrl+p"), ("Save an SVG", SHOT_KEY), None, ("Quit", "q"))),
       ("View", (("Fold the menu", "ctrl+b"), ("Theme", "t"), ("Look", LOOK_KEY))),
       ("Go", (("Home", ""), ("Previous page", "alt+up"), ("Next page", "alt+down"), None, ("Back", "alt+left"),
              ("Forward", "alt+right"))),
       ("Help", (("Keys", "?"),)))
BAR_KEYS: dict[str, int | str] = {item[0]: item[1] or 0 for _, items in BAR for item in items if item}  # no key: page 0


def run_bar(m: Demo, label: str):
    """An item of the menu bar: the same as its key. The focus leaves the bar."""
    key = BAR_KEYS[label]
    ran = (m, fx.send(Key(key))) if key == SHOT_KEY else run(m, key)  # the App takes the screenshot
    after, cmd = ran if isinstance(ran, tuple) else (ran, None)
    return after, [fx.focus(MENU) if m.sidebar else enter_page(after)[1], cmd]


def quit_question(_m: Demo) -> str:
    return "Quit the gallery?"


# ---------------------------------------------------------------- open page and search


def enter_page(m: Demo):
    """The page's first widget gets the focus (none: the page takes the keys itself)."""
    return m, fx.focus(".".join(str(p) for p in m.path))


def first_page(group: str) -> int:
    return next(i for i, p in enumerate(PAGES) if p.group == group)


def open_group(m: Demo, group: str):
    """The first page of a group (its icon in the folded menu); the open page stays when it is of that group."""
    return m if m.page.group == group else enter_page(m.go(first_page(group)))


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
def resized(m: Demo, msg: Resize):
    """The first size comes before the first frame: the menu starts with the focus, not the menu bar drawn before it."""
    sized = m.set(rows=msg.height)
    return sized if m.rows else (sized, fx.focus(MENU))


@update.key(FOCUS_KEY, help="menu")
def to_menu(m: Demo):
    return m.set(searching=False, sidebar=True), fx.focus(MENU)


update.mount(Demo.path, Demo.page_update)  # the open page: its keys, timers and footer hints on its state
update.mount(menu)


@update.fallback
def leave_page(m: Demo, msg: Any):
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


def sidebar_offset(section: int, height: int) -> int:
    """Where a menu of `height` rows scrolls to follow the selected page, keeping lines above it for the group title
    (fewer when the page would not fit under them)."""
    row = sidebar_rows().index(section)
    return max(0, row - min(SIDEBAR_CONTEXT, max(0, height - 1)))


class MenuScroll(Model):
    """How far the wheel scrolled the menu (None: it follows the open page). The App keeps it."""

    offset: int | None = None
    hints = (("↑/↓", "section"), ("enter", "open"))


class Sidebar(Widget):
    """The pages grouped by category: ↑/↓ change the page (`on_change(model, section)`), a click goes to one
    (`on_pick`), enter opens it (`on_open`), other keys go to `on_key(model, key)`. Each row is the
    click target ("nav", index)."""

    __slots__ = ("section", "shown_rows")

    def __init__(self, section: int, *, on_change=None, on_pick=None, on_open=None, on_key=None, **layout) -> None:
        events = {"change": on_change, "pick": on_pick, "open": on_open, "key": on_key}
        super().__init__(state=MenuScroll(), key=MENU, on=events, **layout)
        self.section = section
        self.shown_rows = SIDEBAR_CONTEXT + 1  # the rows it was drawn in, known after the first frame

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return isinstance(msg.target, tuple) and msg.target[:1] == ("nav",)
        return (isinstance(msg, Scroll) and not msg.sideways) or (isinstance(msg, Key) and msg.name not in FREE_KEYS)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        if isinstance(msg, Scroll):
            return MenuScroll(clamp(self._offset() + msg.delta * WHEEL_ROWS, 0, SIDEBAR_ROWS - 1)), ()
        if isinstance(msg, Click):
            return MenuScroll(), (("pick", msg.target[1]),)
        if msg.name in MENU_STEPS:
            return MenuScroll(), (("change", (self.section + MENU_STEPS[msg.name]) % len(PAGES)),)
        return self.state, ((("open", self.section),) if msg.name in OPEN_KEYS else (("key", msg),))

    def _row(self, item: int | str | None) -> Node:
        if item is None:
            return Text("")
        if isinstance(item, str):
            return Text((GROUP_ICONS[item], "$primary"), f" {item.upper()}", style="$muted", wrap=False)
        on = item == self.section
        selected = "bold $bg on $primary" if self.focused else "bold on $surface"
        label = Text(f" {'›' if on else ' '} {PAGES[item].name}", wrap=False)
        return Box(label, style=selected if on else None, id=("nav", item))  # the whole row is the target

    def _offset(self) -> int:
        return sidebar_offset(self.section, self.shown_rows) if self.state.offset is None else self.state.offset

    def _tree(self) -> Node:
        return Viewport(Col(*(self._row(item) for item in sidebar_rows())), self._offset())

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._tree().measure(max_w)

    def _render(self, buf, rect: Rect) -> None:
        self.shown_rows = rect.h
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


def brand(*beside: Node) -> Clickable:
    """The mark at the top of the menu, and what goes beside it: back to the first page."""
    return Clickable(Row(Text(MARK, style="$primary", wrap=False), *beside, gap=2), on_click=Demo.go, value=0,
                     tip="home", key="home")


def rail_icon(name: str, small: str, big: bool, style: str | None) -> Text:
    """An icon as wide as the folded menu, on one row or, large, on two."""
    rows = [f" {row} " for row in BIG_ICONS[name]] if big else [f"   {small}   "]
    return Text("\n".join(rows), style=style, wrap=False)


def rail(m: Demo) -> Panel:
    """The menu folded: the mark, an icon for each group (the open page's is lit) and the pinned actions."""
    large = m.icons == "large"
    big = large and m.rows >= BIG_ROWS
    lit = "$primary on $surface" if big else "bold $bg on $primary"  # filled, the pixels of a large one would merge
    groups = [Clickable(rail_icon(group, icon, big, lit if group == m.page.group else None),
                        on_click=open_group, value=group, tip=group, key=("group", group))
              for group, icon in GROUP_ICONS.items()]
    if m.rows < PINNED_ROWS:
        return Panel(Col(*groups, gap=1), padding=0, width=RAIL)
    big = large and m.rows >= BIG_ACTION_ROWS
    actions = [Clickable(rail_icon(name, icon, big, "$muted"), on_click=run, value=ACTIONS[name], tip=name,
                         key=("pinned", name)) for name, icon in PINNED.items()]
    top = Row(brand(), justify="center")
    return Panel(Col(top, Rule(), Col(*groups, gap=1), Spacer(), Rule(), Col(*actions, gap=1 if big else 0)),
                 padding=0, width=RAIL)


def sidebar(m: Demo) -> Panel:
    """The pages, with the brand over them and the pinned actions under them when the terminal has the rows."""
    pages = Sidebar(m.section, on_change=Demo.walk, on_pick=Demo.go, on_open=enter_page, on_key=menu, grow=1)
    if m.rows < PINNED_ROWS:
        return Panel(pages)
    actions = (Clickable(Row(Text(f"{icon} {name}"), Spacer(), Text(f"{ACTIONS[name]} ", style="$muted")), on_click=run,
                         value=ACTIONS[name], key=("pinned", name)) for name, icon in PINNED.items())
    name = Col(Row(Text("TUITELA", style="bold $primary"), Spinner(), gap=1), Text("gallery", style="$muted"))
    return Panel(Col(brand(name), Rule(), pages, Rule(), *actions))


def shell(m: Demo, ratio: float, limits: tuple[float, float]) -> SplitPane:
    """The menu and the page. Each width keeps its own divider, so the menu stays readable on a narrow terminal."""
    return SplitPane(Box(sidebar(m), padding=(0, 1, 0, 0)), Box(main_column(m), padding=(0, 0, 0, 1)),
                     ratio=ratio, minimum=limits[0], maximum=limits[1], key=("shell", ratio))


def button(label: str, on_click: Any, tip: str, on: bool = True) -> Clickable:
    """A button of one cell in the toolbar, muted when it has nothing to do."""
    return Clickable(Text(label, style=None if on else "$muted"), on_click=on_click, tip=tip, key=label)


def picked_crumb(m: Demo, i: int):
    """A part of the path: the first page of the gallery, or of the group."""
    return run(m, (0, first_page(m.page.group), m.section)[i])


def toolbar(m: Demo, *, search: bool, theme_name: bool, clock: bool) -> Row:
    """Over the page: fold the menu, go back and forward, where the page is, and what the width has room for."""
    crumbs = Breadcrumbs(("tuitela", m.page.group, m.page.name), on_pick=picked_crumb, key="crumbs")
    parts: list[Node] = [button("◧", toggle_sidebar, "menu (ctrl+b)"), Text(" │ ", style="$border"),
                         button("←", back, "back (alt+left)", bool(m.behind)), Text(" "),
                         button("→", forward, "forward (alt+right)", bool(m.ahead)), Text("  "), crumbs, Spacer()]
    if search:
        field = Box(Row(Text("⌕ Search…", style="$muted"), Spacer(), Text("ctrl+p", style="$muted")), padding=(0, 1),
                    width=SEARCH, style="on $surface")
        parts.append(Clickable(field, on_click=open_palette, key="search"))
    else:
        parts.append(button("⌕", open_palette, "search (ctrl+p)"))
    if theme_name:
        parts += [Text("  "), Clickable(Text(look.theme.name, style="$muted", wrap=False), on_click=theme,
                                        tip="theme (ctrl+t)")]
    if clock:
        parts += [Text("  "), Clock()]
    return Row(*parts)


def pager(m: Demo) -> Row:
    """Under the page: the pages before and after it, in the order of the menu."""
    parts: list[Node] = [Spacer()]
    if m.section > 0:
        parts.insert(0, Clickable(Text(f"← {PAGES[m.section - 1].name}", style="$muted", wrap=False),
                                  on_click=previous_page, tip="previous page (alt+up)", key="previous"))
    if m.section < len(PAGES) - 1:
        parts.append(Clickable(Text(f"{PAGES[m.section + 1].name} →", style="$primary", wrap=False),
                               on_click=next_page, tip="next page (alt+down)", key="next"))
    return Row(*parts)


def main_column(m: Demo) -> Col:
    """The toolbar, the open page and, when the terminal has the rows, the pager under it."""
    bar = partial(toolbar, m)
    return Col(Fit({0: partial(bar, search=False, theme_name=False, clock=False),
                    TOOLBAR_SEARCH: partial(bar, search=True, theme_name=False, clock=False),
                    TOOLBAR_THEME: partial(bar, search=True, theme_name=True, clock=False),
                    TOOLBAR_CLOCK: partial(bar, search=True, theme_name=True, clock=True)}),
               Box(page_view(m), grow=1), *((pager(m),) if m.rows >= PAGER_ROWS else ()), gap=1, grow=1)


def view(m: Demo):
    footer = Footer(None, f"{m.section + 1}/{len(PAGES)}")
    bar = Menu(BAR, horizontal=True, on_pick=run_bar, key="bar") if m.rows >= PINNED_ROWS else None
    with Box(padding=(0 if bar else 1, 2), grow=1), Dock(top=bar, bottom=footer, gap=1):
        if not m.sidebar:
            yield Row(rail(m), main_column(m), gap=2, grow=1)
            return
        yield Fit({0: partial(shell, m, NARROW_RATIO, NARROW_LIMITS),
                   WIDE: partial(shell, m, SIDEBAR_RATIO, SIDEBAR_LIMITS)})


def main() -> None:
    App(Demo(), update, view, hover=True, keys=AppKeys(screenshot=SHOT_KEY, record="f11"), border="square",
        confirm_quit=quit_question, select=True, focus_events=True, meter=True).run()
