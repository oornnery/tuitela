"""Helpers for an immutable model: base class with `.set()` and tuple operations (focus lives in `focus.py`)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, TypeVar

from .keys import Paste

if TYPE_CHECKING:  # the type checker knows typing_extensions; at runtime it is not a dependency
    from typing_extensions import dataclass_transform
else:
    try:
        from typing import dataclass_transform
    except ImportError:  # Python 3.10
        def dataclass_transform(**_kw):
            return lambda cls: cls

T = TypeVar("T")
M = TypeVar("M", bound="Model")


@dataclass_transform(frozen_default=True)
class Model:
    """Base for the app state: subclasses become frozen dataclasses.

        class Todos(Model):
            items: tuple[str, ...] = ()
            selected: int = 0

        m.set(selected=2)     # copy with the field changed
    """

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        dataclass(frozen=True)(cls)

    def set(self: M, **changes: Any) -> M:
        return replace(self, **changes)  # type: ignore[type-var]  # ty: ignore[invalid-argument-type]


def clamp(value: int, low: int, high: int) -> int:
    """Clamp to [low, high]; with high < low returns low (empty list)."""
    return max(low, min(value, high))


def set_at(items: tuple[T, ...], i: int, value: T) -> tuple[T, ...]:
    return items[:i] + (value,) + items[i + 1 :]


def remove_at(items: tuple[T, ...], i: int) -> tuple[T, ...]:
    return items[:i] + items[i + 1 :]


def insert_at(items: tuple[T, ...], i: int, value: T) -> tuple[T, ...]:
    return items[:i] + (value,) + items[i:]


def move(items: tuple[T, ...], i: int, delta: int) -> tuple[tuple[T, ...], int]:
    """Move item i by `delta` positions. Return (items, new index)."""
    j = clamp(i + delta, 0, len(items) - 1)
    if i == j:
        return items, i
    item = items[i]
    return insert_at(remove_at(items, i), j, item), j


# ---------------------------------------------------------------- widget state

_PAGE = 10


HISTORY_LIMIT = 200  # undo steps kept per field
TAB = "    "  # tab in a multiline field
_MOVES = frozenset({"left", "right", "home", "end", "ctrl+e", "ctrl+left", "ctrl+right"})
_VERTICAL = frozenset({"up", "down"})
_EDITS = frozenset({"backspace", "delete", "ctrl+u", "ctrl+w", "ctrl+backspace", "alt+backspace", "ctrl+delete",
                    "ctrl+a", "ctrl+z", "ctrl+y"})
_DELETES = frozenset({"backspace", "delete", "ctrl+w", "ctrl+backspace", "alt+backspace", "ctrl+delete"})


def _is_word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _word_left(text: str, i: int) -> int:
    while i > 0 and not _is_word(text[i - 1]):
        i -= 1
    while i > 0 and _is_word(text[i - 1]):
        i -= 1
    return i


def _word_right(text: str, i: int) -> int:
    while i < len(text) and not _is_word(text[i]):
        i += 1
    while i < len(text) and _is_word(text[i]):
        i += 1
    return i


def _line_bounds(text: str, i: int) -> tuple[int, int]:
    start = text.rfind("\n", 0, i) + 1
    end = text.find("\n", i)
    return start, len(text) if end < 0 else end


class Field(Model):
    """Editable text with cursor, selection and undo. `multiline=True` for TextArea.

        name = Field()                 # in the model
        m.set(name=m.name.handle(key)) # in update
        Input(m.name)                  # in the view (Input and TextArea accept Field)

    Keys: arrows, home/end (ctrl+e = end), ctrl+←/→ by word, shift+(arrows/home/end) selects,
    ctrl+a selects all, backspace/delete, ctrl+w, ctrl+backspace and alt+backspace delete the previous
    word, ctrl+delete the next one, ctrl+u up to the start of the line, ctrl+z undoes and ctrl+y redoes.
    ctrl+c is left to the app: `return m, copy(m.field.copy())`.

    The history (`undo_stack`, `redo_stack`, `typing`) is not compared: two fields with the
    same text, cursor and selection are equal, whether typed or created ready.
    """

    value: str = ""
    cursor: int = -1  # -1: end of the text
    multiline: bool = False
    max_length: int | None = None
    allowed: str | None = None  # regex of ONE accepted character, e.g. r"[0-9]" (digits only)
    anchor: int | None = None  # the other end of the selection (None: nothing selected)
    undo_stack: tuple[tuple[str, int], ...] = field(default=(), compare=False, repr=False)
    redo_stack: tuple[tuple[str, int], ...] = field(default=(), compare=False, repr=False)
    typing: bool = field(default=False, compare=False, repr=False)  # consecutive letters become a single step

    def __post_init__(self) -> None:
        if self.cursor < 0 or self.cursor > len(self.value):
            object.__setattr__(self, "cursor", len(self.value))
        if self.anchor is not None:
            object.__setattr__(self, "anchor", clamp(self.anchor, 0, len(self.value)))

    @property
    def text(self) -> str:
        return self.value

    @property
    def selection(self) -> tuple[int, int] | None:
        """(start, end) of the selected span, or None."""
        if self.anchor is None or self.anchor == self.cursor:
            return None
        return min(self.anchor, self.cursor), max(self.anchor, self.cursor)

    @property
    def selected_text(self) -> str:
        sel = self.selection
        return self.value[sel[0] : sel[1]] if sel else ""

    def copy(self) -> str:
        """The selected text ("" with no selection), for `tuitela.effects.copy`."""
        return self.selected_text

    def cut(self) -> tuple[Field, str]:
        """Remove the selection from the text: return (new field, cut text)."""
        sel = self.selection
        return (self._splice(*sel, ""), self.selected_text) if sel else (self, "")

    def select_all(self) -> Field:
        return self.set(anchor=0, cursor=len(self.value), typing=False)

    def clear(self) -> Field:
        return self._splice(0, len(self.value), "")

    def set_text(self, text: str, cursor: int = -1) -> Field:
        """Replace the whole text (undoable); cursor -1 goes to the end."""
        changed = self._splice(0, len(self.value), text)
        return changed.set(cursor=len(text) if cursor < 0 else clamp(cursor, 0, len(text)))

    def paste(self, text: str) -> Field:
        """Insert pasted text at the cursor, replacing the selection (single line: line breaks become spaces)."""
        if not self.multiline:
            text = " ".join(text.splitlines())
        if self.allowed is not None:
            text = "".join(ch for ch in text if re.fullmatch(self.allowed, ch))
        start, end = self._span()
        if self.max_length is not None:
            text = text[: max(0, self.max_length - (len(self.value) - (end - start)))]
        return self._splice(start, end, text)

    def undo(self) -> Field:
        if not self.undo_stack:
            return self
        value, cursor = self.undo_stack[-1]
        return self.set(value=value, cursor=cursor, anchor=None, undo_stack=self.undo_stack[:-1],
                        redo_stack=self.redo_stack + ((self.value, self.cursor),), typing=False)

    def redo(self) -> Field:
        if not self.redo_stack:
            return self
        value, cursor = self.redo_stack[-1]
        return self.set(value=value, cursor=cursor, anchor=None, redo_stack=self.redo_stack[:-1],
                        undo_stack=self.undo_stack + ((self.value, self.cursor),), typing=False)

    def find(self, text: str, *, backwards: bool = False) -> Field:
        """Select the next occurrence of `text` after the cursor (or before, with `backwards`),
        wrapping around the text if needed. With no occurrence (or empty `text`), return the field itself."""
        if not text:
            return self
        if backwards:
            i = self.value.rfind(text, 0, self._span()[0])
            i = self.value.rfind(text) if i < 0 else i
        else:
            i = self.value.find(text, self.cursor)
            i = self.value.find(text) if i < 0 else i
        if i < 0:
            return self
        return self.set(anchor=i, cursor=i + len(text), typing=False)

    def handle(self, key) -> Field:
        if isinstance(key, Paste):
            return self.paste(key.text)
        k = key.name
        if len(k) == 1:
            return self._type(k)
        base = k.replace("shift+", "")
        if self._moves(base):
            return self._move(self._target(base), select="shift+" in k)
        return self._command(k)

    def handles(self, key) -> bool:
        """True if the key edits the text (to decide whether it belongs to the field or to a shortcut)."""
        name = getattr(key, "name", None)
        if name is None:
            return isinstance(key, Paste)
        if len(name) == 1 or name in _EDITS:
            return True
        return self._moves(name.replace("shift+", "")) or (self.multiline and name in ("enter", "tab"))

    # ------------------------------------------------------------ internals

    def _moves(self, base: str) -> bool:
        return base in _MOVES or (self.multiline and base in _VERTICAL)

    def _span(self) -> tuple[int, int]:
        """The selection, or the cursor as an empty span."""
        return self.selection or (self.cursor, self.cursor)

    def _splice(self, start: int, end: int, text: str, *, merge: bool = False) -> Field:
        """Replace value[start:end] with `text`, keeping the previous state for undo."""
        value = self.value[:start] + text + self.value[end:]
        cursor = start + len(text)
        if value == self.value:
            return self.set(cursor=cursor, anchor=None, typing=False)
        undo = self.undo_stack if merge else (self.undo_stack + ((self.value, self.cursor),))[-HISTORY_LIMIT:]
        return self.set(value=value, cursor=cursor, anchor=None, undo_stack=undo, redo_stack=(), typing=False)

    def _type(self, ch: str) -> Field:
        if self.allowed is not None and not re.fullmatch(self.allowed, ch):
            return self
        start, end = self._span()
        if self.max_length is not None and len(self.value) - (end - start) >= self.max_length:
            return self
        merge = self.typing and start == end  # continues the undo step of the word being typed
        return self._splice(start, end, ch, merge=merge).set(typing=not ch.isspace())

    def _target(self, base: str) -> int:
        """Where the cursor goes with the movement key `base` (without shift)."""
        c, text = self.cursor, self.value
        start, end = _line_bounds(text, c) if self.multiline else (0, len(text))
        match base:
            case "left":
                return max(0, c - 1)
            case "right":
                return min(len(text), c + 1)
            case "home":
                return start
            case "end" | "ctrl+e":
                return end
            case "ctrl+left":
                return _word_left(text, c)
            case "ctrl+right":
                return _word_right(text, c)
        return self._vertical(base == "up", start, end)

    def _vertical(self, up: bool, start: int, end: int) -> int:
        if up and start == 0:
            return 0
        if not up and end == len(self.value):
            return len(self.value)
        ls, le = _line_bounds(self.value, start - 1 if up else end + 1)
        return min(ls + self.cursor - start, le)

    def _move(self, target: int, *, select: bool) -> Field:
        if select:
            anchor = self.cursor if self.anchor is None else self.anchor
            return self.set(cursor=target, anchor=anchor, typing=False)
        sel = self.selection
        if sel and abs(target - self.cursor) == 1:  # ←/→ with a selection: go to its end
            target = sel[0] if target < self.cursor else sel[1]
        return self.set(cursor=target, anchor=None, typing=False)

    def _command(self, k: str) -> Field:
        sel, c, text = self.selection, self.cursor, self.value
        if sel and k in _DELETES:
            return self._splice(*sel, "")
        match k:
            case "backspace":
                return self._splice(max(0, c - 1), c, "")
            case "delete":
                return self._splice(c, min(len(text), c + 1), "")
            case "ctrl+w" | "ctrl+backspace" | "alt+backspace":
                return self._splice(_word_left(text, c), c, "")
            case "ctrl+delete":
                return self._splice(c, _word_right(text, c), "")
            case "ctrl+u":
                return self._splice(_line_bounds(text, c)[0] if self.multiline else 0, c, "")
            case "ctrl+a":
                return self.select_all()
            case "ctrl+z":
                return self.undo()
            case "ctrl+y":
                return self.redo()
            case "enter" if self.multiline:
                return self._splice(*self._span(), "\n")
            case "tab" if self.multiline:
                return self._splice(*self._span(), TAB)
        return self


class Selection(Model):
    """Selected index in a list of `count` items. Handles ↑/↓, j/k, home/end and pgup/pgdn.

        sel = Selection(count=len(items))
        m.set(sel=m.sel.handle(key))
        ListView(items, m.sel.index)
    """

    index: int = 0
    count: int = 0
    wrap: bool = False

    def move(self, delta: int) -> Selection:
        if self.count <= 0:
            return self.set(index=0)
        if self.wrap:
            return self.set(index=(self.index + delta) % self.count)
        return self.set(index=clamp(self.index + delta, 0, self.count - 1))

    def to(self, index: int) -> Selection:
        return self.set(index=clamp(index, 0, max(0, self.count - 1)))

    def resize(self, count: int) -> Selection:
        return self.set(count=count, index=clamp(self.index, 0, max(0, count - 1)))

    def handle(self, key) -> Selection:
        name = getattr(key, "name", None)  # a Paste has no name: the selection ignores it
        step = {"up": -1, "k": -1, "down": 1, "j": 1, "pgup": -_PAGE, "pgdn": _PAGE}.get(name)
        if step is not None:
            return self.move(step)
        if name == "home":
            return self.to(0)
        if name == "end":
            return self.to(self.count - 1)
        return self

    def handles(self, key) -> bool:
        return getattr(key, "name", None) in ("up", "k", "down", "j", "pgup", "pgdn", "home", "end")


def approach(value: float, target: float, rate: float = 0.2, epsilon: float = 0.001) -> float:
    """Move a fraction of the way to `target` (smooth animation on each tick)."""
    if abs(target - value) < epsilon:
        return target
    return value + (target - value) * rate
