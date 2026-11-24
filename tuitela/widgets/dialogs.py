"""Picker dialogs: file (folder tree), date (calendar) and color (swatch grid and generated palette).

    return m, pick_file(".", tag="open")             # later Picked("open", Path) or Cancelled("open") arrives
                                                     # (a file dragged onto the terminal is picked right away)
    return m, pick_date(tag="due")                   # Picked("due", date)
    return m, pick_color("#7aa2f7", tag="color")     # Picked("color", "#rrggbb")
"""

from __future__ import annotations

import colorsys
import os
import re
from collections.abc import Hashable
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from ..core.drag import dropped_paths
from ..core.effects import Cancelled, OpenDialog, Picked, fuzzy
from ..core.keys import Click, Key, Paste, Scroll
from ..core.state import Field, clamp
from ..layout.overlay import Modal
from ..layout.stack import row
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node, Text
from ..render.style import Style
from ..render.theme import current_theme
from .controls import Breadcrumbs
from .forms import Input
from .lists import Help, ListView
from .visual import Calendar, DateState

# ---------------------------------------------------------------- file

MAX_ENTRIES = 500  # entries listed per folder (huge folders get cut off)
FILE_ROWS = 12
PAGE = 10
INDENT = 2
FILE_DIALOG_WIDTH = 72
MAX_CRUMBS = 4  # path parts shown (the last ones)

Entry = tuple[Path, bool]  # (path, is folder)


def list_entries(path: Path, *, show_hidden: bool = False, only_dirs: bool = False) -> tuple[Entry, ...]:
    """Contents of a folder: folders first, then files, in alphabetical order.
    An unreadable folder returns (); symbolic links are not followed (they do not count as folders)."""
    found: list[Entry] = []
    try:
        with os.scandir(path) as it:
            for entry in it:
                if not show_hidden and entry.name.startswith("."):
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if is_dir or not only_dirs:
                    found.append((Path(entry.path), is_dir))
    except OSError:
        return ()
    found.sort(key=lambda e: (not e[1], e[0].name.lower()))
    return tuple(found[:MAX_ENTRIES])


@dataclass(frozen=True)
class FileRow:
    path: Path
    is_dir: bool
    depth: int


@dataclass(frozen=True)
class FileDialog:
    root: Path
    tag: Hashable
    show_hidden: bool
    only_dirs: bool
    listings: tuple[tuple[Path, tuple[Entry, ...]], ...] = ()  # only for folders already opened
    expanded: frozenset = frozenset()
    field: Field = Field()  # filter; when saving, it is the file name
    sel: int = 0
    save: bool = False
    in_tree: bool = False  # when saving: tab moved the focus from the name field to the folder tree
    confirm: Path | None = None  # file that already exists, waiting for "overwrite?"

    def _list(self, path: Path) -> tuple[Entry, ...]:
        return dict(self.listings).get(path) or ()

    def _with_listing(self, path: Path) -> FileDialog:
        if path in dict(self.listings):
            return self
        entries = list_entries(path, show_hidden=self.show_hidden, only_dirs=self.only_dirs)
        return replace(self, listings=self.listings + ((path, entries),))

    def at(self, root: Path) -> FileDialog:
        """Restarts the tree at another folder."""
        field = self.field if self.save else Field()
        fresh = replace(self, root=root, listings=(), expanded=frozenset(), field=field, sel=0)
        return fresh._with_listing(root)

    def rows(self) -> list[FileRow]:
        out: list[FileRow] = []

        def walk(path: Path, depth: int) -> None:
            for child, is_dir in self._list(path):
                out.append(FileRow(child, is_dir, depth))
                if is_dir and child in self.expanded:
                    walk(child, depth + 1)

        walk(self.root, 0)
        query = "" if self.save else self.field.value
        return [r for r in out if fuzzy(query, r.path.name) is not None] if query else out

    def toggle(self, path: Path) -> FileDialog:
        if path in self.expanded:
            return replace(self, expanded=self.expanded - {path})
        return replace(self._with_listing(path), expanded=self.expanded | {path})

    def _activate(self, found: list[FileRow], index: int):
        if not 0 <= index < len(found):
            return self, []
        chosen = found[index]
        if chosen.is_dir and not self.only_dirs:
            return replace(self.toggle(chosen.path), sel=index), []
        return None, [Picked(self.tag, chosen.path)]

    def _move(self, found: list[FileRow], delta: int):
        return replace(self, sel=clamp(self.sel + delta, 0, max(0, len(found) - 1))), []

    def _side(self, found: list[FileRow], name: str):
        """→ opens the highlighted folder; ← closes it."""
        if not found:
            return self, []
        chosen = found[min(self.sel, len(found) - 1)]
        opened = chosen.path in self.expanded
        if chosen.is_dir and opened != (name == "right"):
            return self.toggle(chosen.path), []
        return self, []

    def _dropped(self, paste: Paste):
        """File dropped on the terminal (arrives as a paste): a file is picked, a folder becomes the root.
        When choosing a folder (`only_dirs`), the dropped folder is the answer. Plain text filters."""
        for path in dropped_paths(paste.text):
            if path.is_dir() and not self.only_dirs:
                return self.at(path.resolve()), []
            if path.is_dir() == self.only_dirs:
                return None, [Picked(self.tag, path.resolve())]
        if self.field.handles(paste):
            return replace(self, field=self.field.handle(paste), sel=0), []
        return self, []

    def folder(self, found: list[FileRow]) -> Path:
        """Target folder when saving: the highlighted folder, if open; otherwise the folder holding the item."""
        if not found:
            return self.root
        chosen = found[min(self.sel, len(found) - 1)]
        return chosen.path if chosen.path in self.expanded else chosen.path.parent

    def _save(self, found: list[FileRow]):
        name = self.field.value.strip()
        if not name or Path(name).name != name or name in (".", ".."):
            return self, []  # empty or with a path separator: not a file name
        path = self.folder(found) / name
        if path.is_dir():
            return self, []
        if path.exists():
            return replace(self, confirm=path), []
        return None, [Picked(self.tag, path)]

    def _handle_save(self, ev: Any, found: list[FileRow]):
        """What changes when saving; None leaves the event to the common handling (arrows, folders, scrolling)."""
        if self.confirm is not None:
            if isinstance(ev, Key) and ev.name == "enter":
                return None, [Picked(self.tag, self.confirm)]
            return (replace(self, confirm=None), []) if isinstance(ev, (Key, Click)) else (self, [])
        match ev:
            case Key(name="enter"):
                return self._save(found)
            case Key(name="tab" | "shift+tab"):
                return replace(self, in_tree=not self.in_tree), []
            case Key(name="left" | "right") if not self.in_tree:
                return replace(self, field=self.field.handle(ev)), []
            case Click(target=("file-item", int(i))) if 0 <= i < len(found) and not found[i].is_dir:
                return replace(self, sel=i, field=Field(found[i].path.name)), []
            case Paste() if self.field.handles(ev):
                return replace(self, field=self.field.handle(ev)), []
        return None

    def handle(self, ev: Any):
        found = self.rows()
        if self.save and (handled := self._handle_save(ev, found)) is not None:
            return handled
        moves = {"up": -1, "down": 1, "pgup": -PAGE, "pgdn": PAGE}
        match ev:
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Key(name="enter"):
                return self._activate(found, min(self.sel, len(found) - 1))
            case Key(name=name) if name in moves:
                return self._move(found, moves[name])
            case Key(name="left" | "right"):
                return self._side(found, ev.name)
            case Key(name="backspace") if not self.field.value:
                return self.at(self.root.parent), []
            case Key():
                return replace(self, field=self.field.handle(ev), sel=self.sel if self.save else 0), []
            case Click(target=("file-item", int(i))):
                return self._activate(found, i)
            case Click(target=("file-crumbs", int(i))):
                hidden = max(0, len(self.root.parts) - MAX_CRUMBS)
                return self.at(Path(*self.root.parts[: hidden + i + 1])), []
            case Scroll(delta=d):
                return self._move(found, d)
            case Paste():
                return self._dropped(ev)
        return self, []

    def _label(self, r: FileRow) -> Text:
        indent = " " * (INDENT * r.depth)
        if r.is_dir:
            icon = "▾ " if r.path in self.expanded else "▸ "
            return Text(indent, (icon, "$primary"), (r.path.name + "/", "bold"), wrap=False)
        return Text(indent + "  ", r.path.name, wrap=False)

    def _footer(self, found: list[FileRow]) -> list[Node]:
        if not self.save:
            return [Help([("enter", "pick/open"), ("←/→", "close/open"), ("⌫", "up"), ("esc", "cancel")],
                         wrap=False)]
        if self.confirm is not None:
            return [Text((f"{self.confirm.name} already exists. ", "bold $warning"), "enter overwrites · esc back")]
        return [Text(("save to ", "$muted"), f"{self.folder(found).name}/", wrap=False),
                Help([("enter", "save"), ("↑/↓", "folder"), ("tab", "name" if self.in_tree else "folders"),
                      ("←/→", "close/open" if self.in_tree else "cursor"), ("esc", "cancel")], wrap=False)]

    def view(self) -> Node:
        found = self.rows()
        if found:
            body: Node = ListView([self._label(r) for r in found], min(self.sel, len(found) - 1), marker=" ",
                                  height=min(len(found), FILE_ROWS), focused=self.in_tree or not self.save,
                                  id="file-item")
        else:
            body = Text("nothing found" if self.field.value and not self.save else "empty folder or no permission",
                        style="$muted")
        placeholder = "file name…" if self.save else "filter…"
        title = "Save file" if self.save else "Choose folder" if self.only_dirs else "Open file"
        return Modal(
            Breadcrumbs(self.root.parts[-MAX_CRUMBS:], id="file-crumbs"),
            row(Text("› ", style="$primary"),
                Input(self.field.value, self.field.cursor, placeholder, focused=not self.in_tree, grow=1)),
            Text(""),
            body,
            Text(""),
            *self._footer(found),
            title=title,
            width=FILE_DIALOG_WIDTH,
            id="dialog",
        )


def pick_file(start: str | Path = ".", *, tag: Hashable = "file", show_hidden: bool = False,
              only_dirs: bool = False, save: bool = False, name: str = "") -> OpenDialog:
    """Folder tree starting at `start`; type to filter. Replies Picked(tag, Path) or Cancelled(tag).

    With `save=True` the field is the file name (starts as `name`) and the target is the folder opened with → (or the
    root); tab moves the focus between the name field (←/→ move its cursor) and the folder tree (←/→ close and
    open folders); ↑/↓ always pick the folder and typing always goes to the name. If the file already exists, it
    asks for confirmation before replying. The dialog writes nothing: the app does the saving.
    """
    root = Path(start).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"pick_file: {str(root)!r} is not a folder")
    if save and only_dirs:
        raise ValueError("pick_file: save=True and only_dirs=True do not go together")
    return OpenDialog(FileDialog(root, tag, show_hidden, only_dirs, field=Field(name), save=save).at(root))


# ---------------------------------------------------------------- date

DATE_DIALOG_WIDTH = 46


@dataclass(frozen=True)
class DateDialog:
    state: DateState
    tag: Hashable

    @property
    def value(self) -> date:
        return self.state.value

    def handle(self, ev: Any):
        match ev:
            case Key(name="enter" | " "):
                return None, [Picked(self.tag, self.value)]
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Key() if self.state.handles(ev):
                return replace(self, state=self.state.handle(ev)), []
            case Click(target=("date", int(day))):
                return None, [Picked(self.tag, self.value.replace(day=day))]
            case Click(target=("date", str(arrow))):
                return replace(self, state=self.state.click(arrow)), []
        return self, []

    def view(self) -> Node:
        return Modal(
            Calendar(self.state, id="date"),
            Text(""),
            Help([("←↑↓→", "day"), ("pgup/pgdn", "month"), ("{ }", "year"), ("t", "today"), ("enter", "pick")],
                 wrap=False),
            title="Pick a date",
            width=DATE_DIALOG_WIDTH,
            id="dialog",
        )


def pick_date(initial: date | None = None, *, tag: Hashable = "date") -> OpenDialog:
    """Month calendar; arrows move by day/week, pgup/pgdn by month. Replies Picked(tag, date)."""
    if initial is not None and not isinstance(initial, date):
        raise ValueError(f"pick_date: initial must be a date (got {initial!r})")
    return OpenDialog(DateDialog(DateState(initial or date.today()), tag))


# ---------------------------------------------------------------- color

HUES = 12
LIGHTNESS = (0.2, 0.35, 0.5, 0.65, 0.8)
SATURATION = 0.75
THEME_TOKENS = ("$primary", "$secondary", "$success", "$warning", "$error", "$fg", "$muted", "$border",
                "$surface", "$bg")
SWATCH = 3  # columns per swatch: 2 of color + 1 of space
COLOR_DIALOG_WIDTH = HUES * SWATCH + 16
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
HEX_DIGITS = 6
PREVIEW = " " * 4
PALETTE_STEPS = 3  # darker and lighter shades on each side of the color
HUE_STEP = 1 / 24  # 15 degrees
TONE_STEP = 0.05  # saturation and lightness
ADJUST = {"h": (-HUE_STEP, 0, 0), "H": (HUE_STEP, 0, 0), "s": (0, -TONE_STEP, 0), "S": (0, TONE_STEP, 0),
          "l": (0, 0, -TONE_STEP), "L": (0, 0, TONE_STEP)}  # key: (hue, saturation, lightness) change
COLOR_MOVES = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}


def _hex(r: float, g: float, b: float) -> str:
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def _hls(color: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hls(*(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)))


def color_grid() -> tuple[tuple[str, ...], ...]:
    """Color rows: hue x lightness, a row of grays and the theme tokens."""
    hues = tuple(tuple(_hex(*colorsys.hls_to_rgb(h / HUES, light, SATURATION)) for h in range(HUES))
                 for light in LIGHTNESS)
    grays = tuple(_hex(v, v, v) for v in (i / (HUES - 1) for i in range(HUES)))
    return (*hues, grays, THEME_TOKENS)


def resolve_color(color: str) -> str:
    """A theme token ("$primary") becomes the current theme's #rrggbb; #rrggbb stays the same."""
    return current_theme().palette()[color[1:]] if color.startswith("$") else color


def adjust_color(color: str, hue: float = 0, saturation: float = 0, lightness: float = 0) -> str:
    """`color` with its hue turned (fraction of the wheel) and saturation/lightness shifted (clamped to 0..1)."""
    h, light, sat = _hls(resolve_color(color))
    light, sat = min(1, max(0, light + lightness)), min(1, max(0, sat + saturation))
    return _hex(*colorsys.hls_to_rgb((h + hue) % 1, light, sat))


def palette_from(color: str, steps: int = PALETTE_STEPS) -> tuple[str, ...]:
    """Shades of `color`, darkest to lightest (`steps` on each side, the color itself in the middle), then its
    complement. A theme token is resolved first.

        palette_from("#7aa2f7", steps=2)    # (2 darker, "#7aa2f7", 2 lighter, complement)
    """
    base = resolve_color(color).lower()
    if not HEX_COLOR.fullmatch(base):
        raise ValueError(f"palette_from: expected a #rrggbb color or a theme token (got {color!r})")
    if steps < 0:
        raise ValueError(f"palette_from: steps must be >= 0 (got {steps})")
    _, light, _ = _hls(base)
    darker = tuple(adjust_color(base, lightness=-light * k / (steps + 1)) for k in range(steps, 0, -1))
    lighter = tuple(adjust_color(base, lightness=(1 - light) * k / (steps + 1)) for k in range(1, steps + 1))
    return (*darker, base, *lighter, adjust_color(base, hue=0.5))


class _Swatches(Node):
    """Swatch grid; the highlighted one sits between [ ]. Each swatch is a target `(id, row, column)`."""

    __slots__ = ("col", "grid", "row")
    own_targets = True

    def __init__(self, grid: tuple[tuple[str, ...], ...], row: int, col: int, **layout) -> None:
        super().__init__(**layout)
        self.grid, self.row, self.col = grid, row, col

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max(len(r) for r in self.grid) * SWATCH + 1), len(self.grid)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        mark = Style(fg="$fg", bold=True).cell
        for r, colors in enumerate(self.grid[: rect.h]):
            y = rect.y + r
            for c, color in enumerate(colors):
                x = rect.x + c * SWATCH + 1
                buf.put(x, y, "  ", Style(bg=color).cell, rect)
                if (r, c) == (self.row, self.col):
                    buf.put(x - 1, y, "[", mark, rect)
                    buf.put(x + 2, y, "]", mark, rect)
                if self.id is not None:
                    buf.regions.append(((self.id, r, c), Rect(x, y, 2, 1)))


@dataclass(frozen=True)
class ColorDialog:
    """The swatch grid plus a last row, `palette_from(base)`. Moving in the grid makes the marked color the base;
    typing a hex value or adjusting hue/saturation/lightness makes a new base and marks it in the palette row."""

    initial: str
    tag: Hashable
    grid: tuple[tuple[str, ...], ...]
    row: int = 0
    col: int = 0
    base: str = ""
    hex: Field | None = None  # the #rrggbb being typed (None: not typing)

    @property
    def rows(self) -> tuple[tuple[str, ...], ...]:
        return (*self.grid, palette_from(self.base))

    @property
    def color(self) -> str:
        return resolve_color(self.rows[self.row][self.col])

    def _go(self, row: int, col: int) -> ColorDialog:
        row = clamp(row, 0, len(self.grid))
        moved = replace(self, row=row, col=clamp(col, 0, len(self.rows[row]) - 1))
        return moved if row == len(self.grid) else replace(moved, base=moved.color)  # the palette keeps its base

    def _with_base(self, color: str) -> ColorDialog:
        """New base color, marked in the middle of the palette row."""
        return replace(self, base=color.lower(), row=len(self.grid), col=PALETTE_STEPS)

    def _typing(self, hex: Field, ev: Any):
        match ev:
            case Key(name="esc"):
                return replace(self, hex=None), []
            case Key(name="enter"):
                return None, [Picked(self.tag, self.color)]
        if not hex.handles(ev):
            return self, []
        typed = hex.handle(ev)
        done = self._with_base(f"#{typed.value}") if len(typed.value) == HEX_DIGITS else self
        return replace(done, hex=typed), []

    def handle(self, ev: Any):
        if self.hex is not None:
            return self._typing(self.hex, ev)
        match ev:
            case Key(name=name) if name in COLOR_MOVES:
                dr, dc = COLOR_MOVES[name]
                return self._go(self.row + dr, self.col + dc), []
            case Key(name=name) if name in ADJUST:
                return self._with_base(adjust_color(self.color, *ADJUST[name])), []
            case Key(name="#"):
                return replace(self, hex=Field(allowed=r"[0-9a-fA-F]", max_length=HEX_DIGITS)), []
            case Paste(text=text) if HEX_COLOR.fullmatch(text.strip()):
                return self._with_base(text.strip()), []
            case Key(name="enter" | " "):
                return None, [Picked(self.tag, self.color)]
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Click(target=("color", int(r), int(c))):
                return None, [Picked(self.tag, self._go(r, c).color)]
        return self, []

    def _hex_line(self) -> Node:
        if self.hex is None:
            return Text(("# ", "bold $primary"), ("type a hex color", "$muted"), wrap=False)
        return row(Text("# ", style="bold $primary"), Input(self.hex, placeholder="rrggbb", width=HEX_DIGITS + 1))

    def view(self) -> Node:
        color = self.color
        preview = Text(("before ", "$muted"), (PREVIEW, Style(bg=self.initial)), f" {self.initial}   ",
                       ("now ", "$muted"), (PREVIEW, Style(bg=color)), (f" {color}", "bold"), wrap=False)
        keys = ([("enter", "pick"), ("esc", "back")] if self.hex is not None else
                [("←↑↓→", "move"), ("h/H s/S l/L", "hue/sat/light -/+"), ("enter", "pick"), ("esc", "cancel")])
        return Modal(
            _Swatches(self.rows, self.row, self.col, id="color"),
            Text(""),
            preview,
            self._hex_line(),
            Text(""),
            Help(keys),
            title="Pick a color",
            width=COLOR_DIALOG_WIDTH,
            id="dialog",
        )


def _find(grid: tuple[tuple[str, ...], ...], color: str) -> tuple[int, int] | None:
    for r, colors in enumerate(grid):
        for c, value in enumerate(colors):
            if resolve_color(value).lower() == color.lower():
                return r, c
    return None


def pick_color(initial: str = "#7aa2f7", *, tag: Hashable = "color") -> OpenDialog:
    """Color grid (hue x lightness, grays, theme tokens) and a palette row generated from the marked color.
    `#` types an exact hex value; h/H, s/S and l/L turn hue, saturation and lightness. Replies Picked(tag, "#rrggbb").
    """
    if not isinstance(initial, str) or not HEX_COLOR.fullmatch(initial):
        raise ValueError(f"pick_color: initial must be a #rrggbb color (got {initial!r})")
    grid, initial = color_grid(), initial.lower()
    found = _find(grid, initial)
    dialog = ColorDialog(initial, tag, grid, base=initial)
    return OpenDialog(dialog._with_base(initial) if found is None else replace(dialog, row=found[0], col=found[1]))
