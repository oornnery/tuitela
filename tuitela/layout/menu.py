"""Menus: context menus, with submenus, and a menu bar (`horizontal=True`).

    bar: MenuState = MenuState(items=[("File", ["Open", ("Save", "ctrl+s")]), ("Help", ["About"])],
                               horizontal=True)                          # in the model
    Menu(m.bar, on_pick=run)           # in the view: run(m, label); the open submenu floats above the rest
    return m, menu(["Copy", "Paste"], on_pick=run, at=(x, y))            # a context menu: a dialog
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Any, Union

from ..core.effects import Pop, Push, answer, dialog
from ..core.keys import PICK_KEYS, Click, Key, MouseMove
from ..core.state import Model
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import UNSET, Node, Widget
from ..render.style import Style, StyleLike
from ..render.text import str_width, truncate
from .box import Box
from .overlay import BACKDROP

SHORTCUT_GAP = 3  # minimum space between the label and the shortcut
SUBMENU_MARK = "▸"
BACK_KEYS = ("left", "h")
FORWARD_KEYS = ("right", "l")
UP_KEYS = ("up", "k")
DOWN_KEYS = ("down", "j")


@dataclass(frozen=True)
class MenuItem:
    """Menu item: label, shortcut shown on the right, whether it is disabled and the submenu items.

        MenuItem("Save", "ctrl+s"); MenuItem("Delete", disabled=True); MenuItem("Export", items=["PNG", "SVG"])
    """

    label: str
    shortcut: str = ""
    disabled: bool = False
    items: tuple = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "items", tuple(menu_item(i) for i in self.items))


ItemLike = Union[str, tuple, MenuItem, None]  # None is a separator


def menu_item(item: ItemLike) -> MenuItem | None:
    """Normalize an item: str, (label, shortcut), (label, [submenu items]), MenuItem or None (separator)."""
    if item is None or isinstance(item, MenuItem):
        return item
    if isinstance(item, str):
        return MenuItem(item)
    if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], str):
        if isinstance(item[1], str):
            return MenuItem(item[0], item[1])
        if isinstance(item[1], (list, tuple)):
            return MenuItem(item[0], items=tuple(item[1]))
    raise ValueError(f"invalid menu item: {item!r} (use str, (label, shortcut), (label, [items]), "
                     "MenuItem or None)")


def _enabled(item: MenuItem | None) -> bool:
    return item is not None and not item.disabled


class MenuState(Model):
    """Menu items, the marked one and the open submenu (`sub`). Arrows skip separators and disabled items.

        ctx = MenuState(items=["Open", None, "Quit"]); ctx.handle(Key("down")).current.label == "Quit"

    `horizontal=True` is a bar: ←/→ switch menus, ↓ or enter open, esc closes. `open` is true while a submenu
    is open. Given the `tag` of the click targets `(tag, index, ...)` of the `Menu` that draws it, clicks and
    mouse hover are handled too; `_picked(ev, tag)` tells the chosen item.
    """

    items: Sequence = ()  # any sequence of items: kept as a tuple of MenuItem
    index: int = 0
    horizontal: bool = False
    sub: MenuState | None = None

    def __post_init__(self) -> None:
        items = tuple(menu_item(i) for i in self.items)
        usable = [i for i, item in enumerate(items) if _enabled(item)]
        if not usable:
            raise ValueError("menu needs at least one enabled item")
        object.__setattr__(self, "items", items)
        if not (0 <= self.index < len(items) and _enabled(items[self.index])):
            object.__setattr__(self, "index", usable[0])

    @property
    def current(self) -> MenuItem:
        return self.items[self.index]

    @property
    def leaf(self) -> MenuState:
        """The deepest open submenu (or the menu itself)."""
        return self.sub.leaf if self.sub is not None else self

    @property
    def open(self) -> bool:
        """A submenu is open: the App gives the menu every click (one outside closes it)."""
        return self.sub is not None

    @property
    def keeps(self) -> tuple[str, ...]:
        return ("tab",) if self.sub is not None else ()  # tab closes the open submenu instead of moving the focus

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        moves = "←/→" if self.horizontal and self.sub is None else "↑/↓"
        return ((moves, "move"), ("enter", "open/pick"), ("esc", "close")) if self.sub else ((moves, "move"),
                                                                                             ("enter", "open"))

    def move(self, delta: int) -> MenuState:
        i = self.index
        for _ in range(len(self.items)):
            i = (i + delta) % len(self.items)
            if _enabled(self.items[i]):
                return self.set(index=i, sub=None)
        return self

    def to(self, index: int) -> MenuState:
        ok = 0 <= index < len(self.items) and _enabled(self.items[index])
        return self.set(index=index, sub=None) if ok else self

    def expand(self) -> MenuState:
        """Open the submenu of the marked item (if it has one with enabled items)."""
        items = self.current.items
        return self.set(sub=MenuState(items=items)) if any(_enabled(i) for i in items) else self

    def close(self) -> MenuState:
        return self.set(sub=None)

    def at(self, path: Sequence[int]) -> MenuState:
        """Mark the item at the index path, opening the submenus along the way."""
        marked = self.to(path[0])
        if marked.index != path[0]:
            return self
        opened = marked.expand()
        if opened.sub is None or len(path) == 1:
            return opened
        return opened.set(sub=opened.sub.at(path[1:]))

    def _path(self, target: Any, tag: Hashable | None) -> tuple[int, ...] | None:
        """Index path of a target `(tag, i, j, ...)` of this menu; None if the target belongs to another node."""
        if tag is None or not isinstance(target, tuple) or len(target) < 2 or target[0] != tag:
            return None
        path = target[1:]
        return path if all(isinstance(i, int) for i in path) else None

    def _item_at(self, path: Sequence[int]) -> MenuItem | None:
        items, item = self.items, None
        for i in path:
            if not 0 <= i < len(items) or not _enabled(items[i]):
                return None
            item = items[i]
            items = item.items
        return item

    def _picked(self, ev: Any, tag: Hashable | None = None) -> MenuItem | None:
        """The item chosen by `ev` (enter on the marked item or a click on an item without a submenu), or None.
        `tag` names the click targets."""
        item: MenuItem | None
        match ev:
            case Key(name=name) if name in PICK_KEYS:
                item = self.leaf.current
            case Click(target=target) if (path := self._path(target, tag)):
                item = self._item_at(path)
            case _:
                return None
        return item if item is not None and not item.items else None

    def _wants(self, name: str) -> bool:
        """Does an open submenu handle this key? (otherwise it stays with the parent menu)"""
        if self.sub is not None:
            return name == "esc" or name in BACK_KEYS or self.sub._wants(name)
        if name in UP_KEYS + DOWN_KEYS:
            return True
        return name in FORWARD_KEYS + PICK_KEYS and bool(self.current.items)

    def _key_under(self, sub: MenuState, name: str, back: tuple[str, ...], forward: tuple[str, ...]) -> MenuState:
        """A key while the submenu `sub` is open: one of its own, ←/→ on a bar (the menu beside it opens), or
        esc and back, which close it."""
        if sub._wants(name):
            return self.set(sub=sub._key(name))
        if self.horizontal and name in back + forward:
            return self.move(-1 if name in back else 1).expand()
        return self.close() if name == "esc" or name in BACK_KEYS else self

    def _key(self, name: str) -> MenuState:
        back, forward = (BACK_KEYS, FORWARD_KEYS) if self.horizontal else (UP_KEYS, DOWN_KEYS)
        if self.sub is not None:
            return self._key_under(self.sub, name, back, forward)
        if name in back + forward:
            return self.move(-1 if name in back else 1)
        opens = PICK_KEYS + (DOWN_KEYS if self.horizontal else FORWARD_KEYS)
        return self.expand() if name in opens else self

    def handles(self, ev: Any, tag: Hashable | None = None) -> bool:
        match ev:
            case Key(name=name):
                keys: tuple[str, ...] = UP_KEYS + DOWN_KEYS + PICK_KEYS + FORWARD_KEYS
                if self.sub is not None or self.horizontal:
                    keys += BACK_KEYS
                return name in keys or (name == "esc" and self.sub is not None)
            case Click(target=target):
                return self._path(target, tag) is not None or self.sub is not None  # a click outside closes it
            case MouseMove(target=target):
                return self._path(target, tag) is not None
        return False

    def handle(self, ev: Any, tag: Hashable | None = None) -> MenuState:
        match ev:
            case Key(name=name):
                return self._key(name)
            case Click(target=target) if (path := self._path(target, tag)):
                again = self.horizontal and self.sub is not None and path == (self.index,)
                return self.close() if again else self.at(path)  # clicking the open menu again closes it
            case Click():
                return self.close()  # clicked outside an open menu
            case MouseMove(target=target) if (path := self._path(target, tag)):
                closed_bar = self.horizontal and self.sub is None  # the bar only opens on a click or a key
                return self if closed_bar else self.at(path)
        return self


class Menu(Widget):
    """Menu: separators, disabled items in gray, shortcuts on the right and submenus (`▸`).

        Menu(m.bar, on_pick=run)                     # a MenuState: bar or vertical, with the open submenu
        Menu(items, index)                           # drawn only: vertical, no open submenu

    The App routes the keys and clicks of the focused menu: arrows move, enter or → open a submenu, esc or ←
    close it, a click opens or picks, a click outside closes. Picking an item without a submenu calls
    `on_pick(model, label)` and closes the submenus. `horizontal=True` draws a one-line bar; the open
    submenu floats below the item. Each enabled item is a click target `(tag, index)`, submenu items
    `(tag, index, index, ...)`, where the tag is the `id` if given, else the widget.
    """

    __slots__ = ("horizontal", "items", "path")
    own_targets = True
    default_focus = True  # drawn without an App, the marked item is lit

    def __init__(self, items: Sequence[ItemLike] | MenuState, selected: int = 0, *, horizontal: bool = False,
                 on_pick: Callable | None = None, value: Any = UNSET, key: Hashable | None = None,
                 style: StyleLike = None, **layout) -> None:
        names: Sequence[ItemLike]
        if isinstance(items, MenuState):
            state = items
            names, horizontal = items.items, items.horizontal
        else:  # plain items: the App keeps the marked item and the open submenu, as it does for a List
            names = items
            state = MenuState(items=tuple(names), index=selected, horizontal=horizontal)
        super().__init__(style, state=state, key=key, value=value, on={"pick": on_pick},
                         **layout)
        self.items = tuple(menu_item(i) for i in names)
        self.horizontal = horizontal
        self.path: tuple[int, ...] = ()  # indices of the parent menus (filled in submenus)

    @property
    def selected(self) -> int:
        return self.state.index  # from the state the App wired, so a kept state draws too

    @property
    def sub(self) -> MenuState | None:
        return self.state.sub

    def handles(self, msg: Any) -> bool:
        state = self.state
        if state is None:
            return False
        return (getattr(msg, "name", None) == "tab" and state.sub is not None) or state.handles(msg, self._tag())

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state, tag = self.state, self._tag()
        item = state._picked(msg, tag)
        if item is not None:
            return state.close(), (("pick", item.label),)
        if getattr(msg, "name", None) == "tab":
            return state.close(), ()
        return state.handle(msg, tag), ()

    def _hint(self, item: MenuItem) -> str:
        return item.shortcut or (SUBMENU_MARK if item.items else "")

    def _measure(self, max_w: int) -> tuple[int, int]:
        if self.horizontal:
            return max_w, 1
        widths = [str_width(i.label) + (SHORTCUT_GAP + str_width(self._hint(i)) if self._hint(i) else 0)
                  for i in self.items if i is not None]
        return min(max_w, max(widths, default=0) + 2), len(self.items)

    def _target(self, buf: Buffer, index: int, item: MenuItem, rect: Rect) -> None:
        if not item.disabled:
            buf.regions.append(((self._tag(), *self.path, index), rect))

    def _float_sub(self, buf: Buffer, sub: MenuState, x: int, y: int, left: int | None = None) -> None:
        """Submenu box at (x, y); when it does not fit on the right, it ends at column `left` instead."""
        child = Menu(sub, style=self.style, id=self._tag())
        child.path = (*self.path, self.selected)
        box = Box(child, border=True, border_style="$primary", style=Style(fg="$fg", bg="$surface"))
        w, h = box.measure(buf.w)
        if x + w > buf.w and left is not None and left - w >= 0:
            x = left - w
        buf.float(box, Rect(x, y, w, h))

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.horizontal:
            self._bar(buf, rect)
            return
        for row, item in enumerate(self.items[: rect.h]):
            line = Rect(rect.x, rect.y + row, rect.w, 1)
            if item is None:
                buf.put(line.x, line.y, "─" * line.w, Style(fg="$border").cell, line)
                continue
            self._item(buf, line, item, row == self.selected and not item.disabled)
            self._target(buf, row, item, line)
            if self.sub is not None and row == self.selected:
                self._float_sub(buf, self.sub, line.x + line.w + 1, line.y - 1, line.x - 1)

    def _bar_look(self, i: int, item: Any) -> Style:
        """An item of the bar: filled when it is the marked one (with the focus, or with its menu open)."""
        if i == self.selected and not item.disabled and (self.focused or self.sub is not None):
            return self.style | Style(fg="$bg", bg="$primary", bold=True)
        return self.style | (Style(fg="$muted", dim=True) if item.disabled else Style())

    def _bar(self, buf: Buffer, rect: Rect) -> None:
        buf.fill(Rect(rect.x, rect.y, rect.w, 1), " ", self.style.cell)
        x = rect.x
        for i, item in enumerate(self.items):
            if item is None:
                continue
            w = str_width(item.label) + 2
            if x + w > rect.x + rect.w:
                break
            buf.put(x, rect.y, f" {item.label} ", self._bar_look(i, item).cell, rect)
            self._target(buf, i, item, Rect(x, rect.y, w, 1))
            if self.sub is not None and i == self.selected:
                self._float_sub(buf, self.sub, x, rect.y + 1)
            x += w

    def _item(self, buf: Buffer, line: Rect, item: MenuItem, on: bool) -> None:
        if on:
            base = self.style | Style(fg="$bg", bg="$primary", bold=True)
        else:
            base = self.style | (Style(fg="$muted", dim=True) if item.disabled else Style())
        buf.fill(line, " ", base.cell)
        hint = self._hint(item)
        hint_w = str_width(hint)
        buf.put(line.x + 1, line.y, truncate(item.label, max(0, line.w - 2 - hint_w)), base.cell, line)
        if hint:
            hint_style = base if on or item.disabled else base | Style(fg="$muted")
            buf.put(line.x + line.w - 1 - hint_w, line.y, hint, hint_style.cell, line)


class _FloatAt(Node):
    """Whole screen as the `BACKDROP` target and the child floating at (x, y)."""

    __slots__ = ("at", "child")

    def __init__(self, child: Node, at: tuple[int, int], **layout) -> None:
        super().__init__(**layout)
        self.child, self.at = child, at

    def _render(self, buf: Buffer, rect: Rect) -> None:
        w, h = self.child.measure(rect.w)
        buf.float(self.child, Rect(self.at[0], self.at[1], w, h))


MENU_TAG = "menu"  # the click targets of the context menu: (MENU_TAG, index, ...)


class ContextMenu(Model):
    state: MenuState
    at: tuple[int, int]


def _view(c: ContextMenu) -> Node:
    box = Box(Menu(c.state, on_pick=_picked, id=MENU_TAG), border=True, border_style="$primary",
              style=Style(fg="$fg", bg="$surface"))
    return _FloatAt(box, c.at, id=BACKDROP)


def _picked(c: ContextMenu, label: str) -> tuple[ContextMenu, Pop]:
    return c, answer("pick", label)


def menu(items: Sequence[ItemLike], *, on_pick: Callable | None = None, on_cancel: Callable | None = None,
         at: tuple[int, int] = (0, 0)) -> Push:
    """Context menu floating at `at` (x, y), with submenus if the items have `items`.
    Calls `on_pick(model, label)` or `on_cancel(model)`."""
    if len(at) != 2 or any(not isinstance(v, int) or v < 0 for v in at):
        raise ValueError(f"menu: at must be (x, y) with integers >= 0 (got {at!r})")
    floating = ContextMenu(MenuState(items=tuple(items)), (at[0], at[1]))
    return dialog(floating, _view, on_pick=on_pick, on_cancel=on_cancel)
