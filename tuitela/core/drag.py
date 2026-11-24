"""Mouse drag and drop, and files dropped onto the terminal.

The drag state lives in your model (`Drag`); lists and tabs only draw what it says.
Draggable items are the `(id, index)` targets of widgets whose `id` is in `accepts`, and they are
also where you can drop (a target that is only the `id`, like the box around an empty list,
drops at the end). Kanban example, moving cards between two lists:

    class Board(Model):
        todo: tuple = ("wash", "iron")
        done: tuple = ()
        drag: Drag = Drag(accepts=("todo", "done"))

    @update.on((Click, MouseMove, Release))
    def dragging(m, msg):
        if not m.drag.handles(msg):
            return None                                      # click elsewhere: falls through to other handlers
        drag = m.drag.handle(msg)
        lists = move_between({"todo": m.todo, "done": m.done}, *drag.dropped) if drag.dropped else {}
        return m.set(drag=drag, **lists)

    Layers(Row(List(m.todo, drag=m.drag, id="todo"), Box(List(m.done, drag=m.drag, id="done"),
               id="done")), drag_ghost(m.drag, "moving"))     # in the view

A file dragged from the file manager onto the terminal arrives as pasted text (`Paste`):

    @update.on(Paste)
    def pasted(m, msg):
        return m.set(attachments=m.attachments + dropped_paths(msg.text)) if dropped_paths(msg.text) else None
"""

from __future__ import annotations

import os
import shlex
from collections.abc import Hashable, Mapping
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node, Text
from ..render.style import Style
from ..render.text import str_width
from .keys import Click, MouseMove, Release
from .state import Model, insert_at, move, remove_at

DRAGGED = Style(fg="$muted", dim=True)  # the item being dragged
DROP = Style(fg="$primary", bold=True)  # where it will land
DROP_MARKER = "▶"  # on the list row under the pointer
DROP_BAR = "┃"  # between two tabs
GHOST = Style(fg="$bg", bg="$primary", bold=True)
GHOST_OFFSET = 2  # columns between the pointer and the label that follows it
FILE_URL = "file://"


class Drag(Model):
    """State of a drag. `source` is the pressed target (None when idle), `over` the target under the pointer,
    (`x`, `y`) the position. In the state returned for the `Release`, `dropped` is `(source, target)`;
    it only holds for that message (the next `handle` clears it).

        drag: Drag = Drag(accepts=("todo", "done"))        # ids of draggable lists/tabs
        m.set(drag=m.drag.handle(msg))                     # Click, MouseMove and Release
    """

    accepts: tuple = ()
    source: Any = None
    over: Any = None
    x: int = 0
    y: int = 0
    moved: bool = False
    dropped: tuple | None = None

    @property
    def active(self) -> bool:
        """Pressed on an item and already moved the pointer (a still click is not a drag)."""
        return self.source is not None and self.moved

    def draggable(self, target: Any) -> bool:
        """Item `(id, index)` of a widget whose `id` is in `accepts`."""
        return isinstance(target, tuple) and len(target) == 2 and target[0] in self.accepts \
            and isinstance(target[1], int)

    def droppable(self, target: Any) -> bool:
        """An accepted item or the `id` itself (the list area: drops at the end)."""
        return self.draggable(target) or target in self.accepts

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self.draggable(msg.target) or self.source is not None
        return isinstance(msg, (MouseMove, Release)) and self.source is not None

    def handle(self, msg: Any) -> Drag:
        idle = self.set(source=None, over=None, moved=False, dropped=None)
        match msg:
            case Click(target=target) if self.draggable(target):
                return idle.set(source=target, over=target, x=msg.x, y=msg.y)
            case Release() | MouseMove(button=None) if self.source is not None:
                return idle.set(x=msg.x, y=msg.y, dropped=self._drop(msg.target))
            case MouseMove() if self.source is not None:
                # terminals report motion inside the pressed cell too: only leaving it starts the drag
                moved = self.moved or (msg.x, msg.y) != (self.x, self.y)
                return self.set(over=msg.target, x=msg.x, y=msg.y, moved=moved, dropped=None)
        return idle

    def _drop(self, target: Any) -> tuple | None:
        if not self.moved or target == self.source or not self.droppable(target):
            return None
        return self.source, target


def _check_index(items: tuple, i: int, what: str, *, end: bool = False) -> None:
    top = len(items) if end else len(items) - 1
    if not isinstance(i, int) or not 0 <= i <= top:
        raise ValueError(f"{what}: index {i!r} out of a list of {len(items)} items")


def reorder(items: tuple, source_index: int, target_index: int) -> tuple:
    """Take the item at `source_index` and put it at `target_index` (where it was dropped)."""
    _check_index(items, source_index, "reorder: source")
    _check_index(items, target_index, "reorder: target")
    return move(tuple(items), source_index, target_index - source_index)[0]


def move_between(lists: Mapping[Hashable, tuple], source: tuple, target: Any) -> dict:
    """Move the item `source = (list, index)` to `target = (list, index)` or to the end of `target = list`.
    Return a new dict with the changed lists (the original does not change).

        m.set(**move_between({"todo": m.todo, "done": m.done}, *drag.dropped))
    """
    src, i = source
    dst, j = target if isinstance(target, tuple) else (target, None)
    for name in (src, dst):
        if name not in lists:
            raise ValueError(f"move_between: list {name!r} does not exist (have {list(lists)})")
    _check_index(lists[src], i, "move_between: source")
    if src == dst:
        last = len(lists[src]) - 1
        return {**lists, src: reorder(lists[src], i, last if j is None else j)}
    dest = tuple(lists[dst])
    j = len(dest) if j is None else j
    _check_index(dest, j, "move_between: target", end=True)
    return {**lists, src: remove_at(tuple(lists[src]), i), dst: insert_at(dest, j, lists[src][i])}


def drop_index(drag: Drag | None, widget_id: Hashable) -> tuple[int | None, int | None]:
    """(dragged index, index under the pointer) of a widget, or None in each when it is not its own."""
    if drag is None or not drag.active or widget_id is None:
        return None, None
    source = drag.source[1] if drag.source[0] == widget_id else None
    over = drag.over
    target = over[1] if drag.draggable(over) and over[0] == widget_id else None
    return source, target


def drop_bar_x(start: int, end: int, source: int | None, target: int) -> int:
    """Column of the insertion bar between tabs: before the target tab, or after it when the source comes first.
    There is no gap before the first tab: the bar sits on its own edge."""
    if source is not None and source < target:
        return end
    return start - 1 if target > 0 else start


class _Ghost(Node):
    """Label that follows the pointer, above everything."""

    __slots__ = ("at", "label")

    def __init__(self, label: str, at: tuple[int, int]) -> None:
        super().__init__()
        self.label, self.at = label, at

    def _render(self, buf: Buffer, rect: Rect) -> None:
        text = Text(f" {self.label} ", style=GHOST, wrap=False)
        buf.float(text, Rect(self.at[0] + GHOST_OFFSET, self.at[1], str_width(text.plain), 1))


def drag_ghost(drag: Drag, label: str) -> Node | None:
    """Floating label next to the pointer during a drag; None when idle. Use in `Layers(view, ...)`."""
    return _Ghost(label, (drag.x, drag.y)) if drag.active else None


# ---------------------------------------------------------------- dropped files


def _words(text: str) -> list[str]:
    """Split like a shell; unpaired quotes fall back to splitting on spaces."""
    posix = os.name != "nt"  # on Windows the backslash is a folder separator, not an escape
    try:
        words = shlex.split(text, posix=posix)
    except ValueError:
        words = text.split()
    return words if posix else [_unquoted(w) for w in words]


def _unquoted(word: str) -> str:
    """The word without the quotes around it: shlex keeps them when it does not run in POSIX mode."""
    if len(word) > 1 and word[0] == word[-1] and word[0] in "\"'":
        return word[1:-1]
    return word


def _as_path(word: str) -> Path | None:
    if word.startswith(FILE_URL):
        word = _url_path(word)
    try:
        path = Path(word)
        return path if word and path.exists() else None
    except (OSError, ValueError):  # name too long, null byte...
        return None


def _url_path(url: str) -> str:
    """The local path of a `file://` URL. (urllib.request.url2pathname does this, but importing it costs
    about 0.1 s of start-up, for http and email modules this library never uses.)"""
    path = unquote(urlparse(url).path)
    if os.name == "nt" and len(path) > 2 and path[0] == "/" and path[2] == ":":  # /C:/dir -> C:/dir
        path = path[1:]
    return path


def dropped_paths(text: str) -> tuple[Path, ...]:
    """Existing paths in a pasted text: files dragged onto the terminal arrive like this,
    quoted, with escaped spaces (`\\ `), several at once or as `file://` with %20.
    Plain text returns (); never raises."""
    found = (_as_path(w) for w in _words(text))
    return tuple(p for p in found if p is not None)
