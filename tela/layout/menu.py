"""Menus: context menus, with submenus, and a menu bar (`horizontal=True`).

    bar = MenuState(items=[("File", ["Open", ("Save", "ctrl+s")]), ("Help", ["About"])],
                    horizontal=True, id="bar")
    Menu(m.bar)                        # draws the bar and the open submenu above the rest

    @update.on((Key, Click))           # before bind: the chosen item, if any
    def chose(m, ev):
        item = m.bar.picked(ev)
        return (m.set(bar=m.bar.close()), toast(item.label)) if item else None

    update.bind("bar")                 # arrows, enter, esc, click and mouse hover
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Union

from ..core.effects import Cancelled, OpenDialog, Picked
from ..core.keys import Click, Key, MouseMove
from ..core.state import Model
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node
from ..render.style import Style, StyleLike
from ..render.text import str_width, truncate
from .box import Box

SHORTCUT_GAP = 3  # minimum space between the label and the shortcut
SUBMENU_MARK = "▸"
PICK_KEYS = ("enter", " ")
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

    `horizontal=True` is a bar: ←/→ switch menus, ↓ or enter open, esc closes. With `id`, clicks and
    mouse hover over the `(id, index, ...)` targets are handled too. `picked(ev)` tells the chosen item.
    """

    items: tuple = ()
    index: int = 0
    horizontal: bool = False
    sub: MenuState | None = None
    id: Hashable | None = None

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

    def open(self) -> MenuState:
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
        opened = marked.open()
        if opened.sub is None or len(path) == 1:
            return opened
        return opened.set(sub=opened.sub.at(path[1:]))

    def _path(self, target: Any) -> tuple[int, ...] | None:
        """Index path of a target `(id, i, j, ...)` of this menu; None if the target belongs to another node."""
        if self.id is None or not isinstance(target, tuple) or len(target) < 2 or target[0] != self.id:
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

    def picked(self, ev: Any) -> MenuItem | None:
        """The item chosen by `ev` (enter on the marked item or a click on an item without a submenu), or None."""
        match ev:
            case Key(name=name) if name in PICK_KEYS:
                item = self.leaf.current
            case Click(target=target) if (path := self._path(target)):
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

    def _key(self, name: str) -> MenuState:
        back, forward = (BACK_KEYS, FORWARD_KEYS) if self.horizontal else (UP_KEYS, DOWN_KEYS)
        if self.sub is not None:
            if self.sub._wants(name):
                return self.set(sub=self.sub._key(name))
            if self.horizontal and name in back + forward:
                return self.move(-1 if name in back else 1).open()
            return self.close() if name == "esc" or name in BACK_KEYS else self
        if name in back + forward:
            return self.move(-1 if name in back else 1)
        opens = PICK_KEYS + (DOWN_KEYS if self.horizontal else FORWARD_KEYS)
        return self.open() if name in opens else self

    def handles(self, ev: Any) -> bool:
        match ev:
            case Key(name=name):
                keys = UP_KEYS + DOWN_KEYS + PICK_KEYS + FORWARD_KEYS
                if self.sub is not None or self.horizontal:
                    keys += BACK_KEYS
                return name in keys or (name == "esc" and self.sub is not None)
            case Click(target=target):
                return self._path(target) is not None or self.sub is not None  # a click outside closes it
            case MouseMove(target=target):
                return self._path(target) is not None
        return False

    def handle(self, ev: Any) -> MenuState:
        match ev:
            case Key(name=name):
                return self._key(name)
            case Click(target=target) if (path := self._path(target)):
                again = self.horizontal and self.sub is not None and path == (self.index,)
                return self.close() if again else self.at(path)  # clicking the open menu again closes it
            case Click():
                return self.close()  # clicked outside an open menu
            case MouseMove(target=target) if (path := self._path(target)):
                closed_bar = self.horizontal and self.sub is None  # the bar only opens on a click or a key
                return self if closed_bar else self.at(path)
        return self


class Menu(Node):
    """Menu: separators, disabled items in gray, shortcuts on the right and submenus (`▸`).
    With `id`, each enabled item is a target `(id, index)`; submenu items, `(id, index, index, ...)`.

        Menu(m.ctx.items, m.ctx.index, id="ctx")     # vertical, no open submenu
        Menu(m.bar)                                  # a MenuState: bar or vertical, with the open submenu

    `horizontal=True` draws a one-line bar; the open submenu floats below the item.
    """

    __slots__ = ("focused", "horizontal", "items", "path", "selected", "sub")
    own_targets = True

    def __init__(self, items: Sequence[ItemLike] | MenuState, selected: int = 0, *, horizontal: bool = False,
                 focused: bool = True, style: StyleLike = None, **layout) -> None:
        self.sub = None
        if isinstance(items, MenuState):
            state = items
            layout.setdefault("id", state.id)
            items, selected, horizontal, self.sub = state.items, state.index, state.horizontal, state.sub
        super().__init__(style, **layout)
        self.items = tuple(menu_item(i) for i in items)
        self.selected = selected
        self.horizontal = horizontal
        self.focused = focused
        self.path: tuple[int, ...] = ()  # indices of the parent menus (filled in submenus)

    def _hint(self, item: MenuItem) -> str:
        return item.shortcut or (SUBMENU_MARK if item.items else "")

    def _measure(self, max_w: int) -> tuple[int, int]:
        if self.horizontal:
            return max_w, 1
        widths = [str_width(i.label) + (SHORTCUT_GAP + str_width(self._hint(i)) if self._hint(i) else 0)
                  for i in self.items if i is not None]
        return min(max_w, max(widths, default=0) + 2), len(self.items)

    def _target(self, buf: Buffer, index: int, item: MenuItem, rect: Rect) -> None:
        if self.id is not None and not item.disabled:
            buf.regions.append(((self.id, *self.path, index), rect))

    def _float_sub(self, buf: Buffer, sub: MenuState, x: int, y: int, left: int | None = None) -> None:
        """Submenu box at (x, y); when it does not fit on the right, it ends at column `left` instead."""
        child = Menu(sub.items, sub.index, style=self.style, id=self.id)
        child.sub, child.path = sub.sub, (*self.path, self.selected)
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

    def _bar(self, buf: Buffer, rect: Rect) -> None:
        buf.fill(Rect(rect.x, rect.y, rect.w, 1), " ", self.style.cell)
        x = rect.x
        for i, item in enumerate(self.items):
            if item is None:
                continue
            w = str_width(item.label) + 2
            if x + w > rect.x + rect.w:
                break
            on = i == self.selected and not item.disabled and (self.focused or self.sub is not None)
            if on:
                base = self.style | Style(fg="$bg", bg="$primary", bold=True)
            else:
                base = self.style | (Style(fg="$muted", dim=True) if item.disabled else Style())
            buf.put(x, rect.y, f" {item.label} ", base.cell, rect)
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
    """Whole screen as the `(id, "backdrop")` target and the child floating at (x, y)."""

    __slots__ = ("at", "child")

    def __init__(self, child: Node, at: tuple[int, int], **layout) -> None:
        super().__init__(**layout)
        self.child, self.at = child, at

    def _render(self, buf: Buffer, rect: Rect) -> None:
        w, h = self.child.measure(rect.w)
        buf.float(self.child, Rect(self.at[0], self.at[1], w, h))


@dataclass(frozen=True)
class MenuDialog:
    state: MenuState
    tag: Hashable
    at: tuple[int, int]

    def handle(self, ev: Any):
        match ev:
            case Key(name="esc") if self.state.sub is None:
                return None, [Cancelled(self.tag)]
            case Click(target=("menu", "backdrop")):
                return None, [Cancelled(self.tag)]
        item = self.state.picked(ev)
        if item is not None:
            return None, [Picked(self.tag, item.label)]
        if self.state.handles(ev):
            return replace(self, state=self.state.handle(ev)), []
        return self, []

    def view(self) -> Node:
        box = Box(Menu(self.state), border=True, border_style="$primary", style=Style(fg="$fg", bg="$surface"))
        return _FloatAt(box, self.at, id=("menu", "backdrop"))


def menu(items: Sequence[ItemLike], *, tag: Hashable = "menu", at: tuple[int, int] = (0, 0)) -> OpenDialog:
    """Context menu floating at `at` (x, y), with submenus if the items have `items`.
    Replies Picked(tag, label) or Cancelled(tag)."""
    if len(at) != 2 or any(not isinstance(v, int) or v < 0 for v in at):
        raise ValueError(f"menu: at must be (x, y) with integers >= 0 (got {at!r})")
    return OpenDialog(MenuDialog(MenuState(items=tuple(items), id="menu"), tag, tuple(at)))
