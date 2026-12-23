"""Helpers for an immutable model: base class with `.set()` and tuple operations."""

from __future__ import annotations

import inspect
import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass, field, replace
from functools import partial
from itertools import accumulate, pairwise
from typing import TYPE_CHECKING, Any, NamedTuple, TypeVar

from .keys import Paste
from .patched import Content, patched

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
        for name in inspect.get_annotations(cls):
            default = cls.__dict__.get(name)
            if _owns_states(default):  # each instance gets its own copy: the App wires states by identity
                setattr(cls, name, field(default_factory=partial(deepcopy, default)))
        dataclass(frozen=True)(cls)

    def set(self: M, **changes: Any) -> M:
        return replace(self, **changes)  # type: ignore[type-var]  # ty: ignore[invalid-argument-type]


def _owns_states(value: Any) -> bool:
    """A default that is a widget state (has `handle`) or a Model, or a tuple holding one at any depth: shared
    between instances it would be wired twice."""
    if isinstance(value, tuple):
        return any(_owns_states(item) for item in value)
    return isinstance(value, Model) or callable(getattr(type(value), "handle", None))


def clamp(value: int, low: int, high: int) -> int:
    """Clamp to [low, high]; with high < low returns low (empty list)."""
    return max(low, min(value, high))


def set_at(items: tuple[T, ...], i: int, value: T) -> tuple[T, ...]:
    return items[:i] + (value,) + items[i + 1 :]


def remove_at(items: tuple[T, ...], i: int) -> tuple[T, ...]:
    return items[:i] + items[i + 1 :]


def insert_at(items: tuple[T, ...], i: int, value: T) -> tuple[T, ...]:
    return items[:i] + (value,) + items[i:]


def move(items: tuple[T, ...], i: int, *, by: int | None = None, to: int | None = None) -> tuple[tuple[T, ...], int]:
    """Move item i `by` positions (stopping at the ends) or `to` a position (where it was dropped). Return (items,
    new index).

        items, i = move(items, i, by=-1)        # one up
        rows, i = move(rows, i, to=dst)         # to where it was dropped
    """
    if (by is None) == (to is None):
        raise TypeError("move: give by= or to=")
    if to is None:
        j = clamp(i + (by or 0), 0, len(items) - 1)
    else:
        for what, k in (("item", i), ("to", to)):
            if not 0 <= k < len(items):
                raise ValueError(f"move: {what} {k!r} out of a list of {len(items)} items")
        j = to
    if i == j:
        return items, i
    item = items[i]
    return insert_at(remove_at(items, i), j, item), j


# ---------------------------------------------------------------- widget state

HISTORY_LIMIT = 200  # undo steps kept per field
HISTORY_CHARS = 1 << 26  # characters the undo steps of a field may hold (removed plus inserted text)
SAME_BLOCK = 4096  # characters compared at once while looking for the part of a new text that did not change
TAB = "    "  # tab in a multiline field
_MOVES = frozenset({"left", "right", "home", "end", "ctrl+e", "ctrl+left", "ctrl+right"})
_VERTICAL = frozenset({"up", "down"})
_EDITS = frozenset({"backspace", "delete", "ctrl+u", "ctrl+w", "ctrl+backspace", "alt+backspace", "ctrl+delete",
                    "ctrl+a", "ctrl+z", "ctrl+y"})
_DELETES = frozenset({"backspace", "delete", "ctrl+w", "ctrl+backspace", "alt+backspace", "ctrl+delete"})


def _is_word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _word_left(text: Content, i: int) -> int:
    while i > 0 and not _is_word(text[i - 1]):
        i -= 1
    while i > 0 and _is_word(text[i - 1]):
        i -= 1
    return i


def _word_right(text: Content, i: int) -> int:
    while i < len(text) and not _is_word(text[i]):
        i += 1
    while i < len(text) and _is_word(text[i]):
        i += 1
    return i


def line_bounds(text: Content, i: int) -> tuple[int, int]:
    start = text.rfind("\n", 0, i) + 1
    end = text.find("\n", i)
    return start, len(text) if end < 0 else end


LINE_BLOCK = 4096  # characters per block of a `Lines` index
LINES_KEPT = 8  # texts whose `Lines` stay cached (a few editors and their last versions)
LINES_CACHED_FROM = 1 << 14  # shorter texts are indexed (and copied) on each call: cheap, and never push out a big one
WRAPS_KEPT = 8  # wrapped long lines whose rows an index keeps


class Lines:
    """Line lookups on a big text without scanning or splitting all of it: built once per text by `lines_of`.

        lines = lines_of(text)
        lines.count           # number of lines
        lines.line_of(i)      # the line (0-based) of character i
        lines.start(n)        # where line n starts (past the end: the last line)
        lines.window(10, 20)  # lines 10 to 19

    The text is cut in blocks of about LINE_BLOCK characters with the line breaks before each one, so a lookup
    scans one block (in C) instead of the text. `Field` edits carry the index over to the new text by recounting
    only the blocks the edit touched.

    `wraps` holds what the widgets that wrap know of the long lines, by (line start, width): where the rows start,
    from the line's start as far as they needed (`tuitela.widgets.input.wrap`). An edit keeps the rows before it.
    """

    __slots__ = ("before", "count", "edges", "text", "wraps")

    def __init__(self, text: Content, edges: list[int] | None = None, before: list[int] | None = None) -> None:
        self.text = text
        if edges is None or before is None:
            edges = [*_blocks(0, len(text)), len(text)]
            before = list(accumulate(_breaks(text, edges), initial=0))
        self.edges = edges  # where each block starts, then the text's length
        self.before = before  # line breaks before each block, then in the whole text
        self.count = before[-1] + 1
        self.wraps: dict[tuple[int, int], list[int]] = {}

    def line_of(self, i: int) -> int:
        i = clamp(i, 0, len(self.text))
        block = self._block(i)
        return self.before[block] + self.text.count("\n", self.edges[block], i)

    def start(self, n: int) -> int:
        n = clamp(n, 0, self.count - 1)
        if n == 0:
            return 0
        block = bisect_left(self.before, n) - 1  # the block holding line break number n
        text, i = self.text[self.edges[block] : self.edges[block + 1]], -1
        for _ in range(n - self.before[block]):
            i = text.find("\n", i + 1)
        return self.edges[block] + i + 1

    def window(self, first: int, end: int) -> list[str]:
        """Lines `first` to `end - 1` (clamped to the text)."""
        first, end = clamp(first, 0, self.count), clamp(end, 0, self.count)
        if first >= end:
            return []
        stop = self.start(end) - 1 if end < self.count else len(self.text)
        return self.text[self.start(first) : stop].split("\n")

    def spans(self, first: int, end: int) -> Iterator[tuple[int, int]]:
        """Where lines `first` to `end - 1` (clamped to the text) start and end, without copying them."""
        at, n, end = self.start(first), max(0, first), min(end, self.count)
        while n < end:
            sizes = [len(line) for line in self.text[at : at + LINE_BLOCK].split("\n")[:-1]]
            if not sizes:  # a long line, or the last one
                sizes = [(self.start(n + 1) - 1 if n + 1 < self.count else len(self.text)) - at]
            for size in sizes[: end - n]:
                yield at, at + size
                at += size + 1
            n += len(sizes)

    def edited(self, start: int, end: int, inserted: str, text: Content) -> Lines:
        """The index of `text`: this text with [start, end) replaced by `inserted`. Only the blocks from the one
        holding `start` to the one holding `end` are cut and counted again; the next ones move by the change."""
        delta = len(inserted) - (end - start)
        a, b = self._block(start), self._block(end)
        lo, hi = self.edges[a], self.edges[b + 1] + delta  # the touched blocks, in the new text
        edges = _blocks(lo, hi)
        breaks = _breaks(text, [*edges, hi])
        moved = sum(breaks) - (self.before[b + 1] - self.before[a])  # line breaks added (or removed, < 0)
        new = Lines(text, [*self.edges[:a], *edges, *(e + delta for e in self.edges[b + 1 :])],
                    [*self.before[:a], *accumulate(breaks, initial=self.before[a]),
                     *(n + moved for n in self.before[b + 2 :])])
        for (line, width), rows in self.wraps.items():
            if line <= start:  # a row's start depends on the text up to the next one's
                new.wraps[line, width] = rows[: max(1, bisect_left(rows, start - line) - 1)]
            elif end < line:  # with its line break: still a line, moved
                new.wraps[line + delta, width] = rows
        return new

    def joined(self) -> Lines:
        """This index for the same text as one str."""
        new = Lines(str(self.text), self.edges, self.before)
        new.wraps = self.wraps
        return new

    def _block(self, i: int) -> int:
        """The block holding character i (the last block for the end of the text)."""
        return min(bisect_right(self.edges, i), len(self.edges) - 1) - 1


def _blocks(lo: int, hi: int) -> list[int]:
    """Starts of the blocks that cut [lo, hi) (one empty block when it is empty)."""
    return list(range(lo, hi, LINE_BLOCK)) or [lo]


def _breaks(text: Content, edges: list[int]) -> list[int]:
    """Line breaks in each block (`edges`: the block starts, then the end of the last one)."""
    return [text.count("\n", a, b) for a, b in pairwise(edges)]


_lines: dict[int, Lines] = {}


def lines_of(text: Content) -> Lines:
    """The `Lines` of `text`. A big one is cached by identity: an unchanged text (the same str through every frame
    and every state copy) is indexed once."""
    if len(text) < LINES_CACHED_FROM:
        return Lines(text)
    found = _lines.pop(id(text), None)  # an entry keeps its text alive: no other str can have that id
    return _keep(Lines(text) if found is None else found)


def _keep(lines: Lines) -> Lines:
    """Cache `lines` as the most recently used; the least recently used goes when the cache is full."""
    if len(_lines) >= LINES_KEPT:
        del _lines[next(iter(_lines))]
    _lines[id(lines.text)] = lines
    return lines


def _spliced(value: Content, start: int, end: int, text: str) -> Content:
    """`value` with [start, end) replaced by `text`; a big one is not copied (`Patched`). An indexed big text (an
    editor's) gets its line index carried over to the new text cheaply."""
    if len(value) - (end - start) + len(text) < LINES_CACHED_FROM:
        return value[:start] + text + value[end:]
    out = patched(value, start, end, text)
    indexed = _lines.get(id(value))
    if indexed is not None:
        _keep(indexed.edited(start, end, text, out))
    return out


class Edit(NamedTuple):
    """One change to a `Field`'s text: at `start`, `removed` became `inserted`."""

    start: int
    removed: str
    inserted: str


class Step(NamedTuple):
    """One undo (or redo) step: its edits in the order they were made, and where the cursor goes back to. Steps
    keep only what changed, so undo depth costs the size of the edits, not of the text."""

    edits: tuple[Edit, ...]
    cursor: int

    @property
    def size(self) -> int:
        return sum(len(e.removed) + len(e.inserted) for e in self.edits)


class Field(Model):
    """Editable text with cursor, selection and undo. `multiline=True` for TextArea.

        name = Field()                 # in the model
        m.set(name=m.name.handle(key)) # in update
        Input(m.name)                  # in the view (Input and TextArea accept Field)

    Keys: arrows, home/end (ctrl+e = end), ctrl+←/→ by word, shift+(arrows/home/end) selects,
    ctrl+a selects all, backspace/delete, ctrl+w, ctrl+backspace and alt+backspace delete the previous
    word, ctrl+delete the next one, ctrl+u up to the start of the line, ctrl+z undoes and ctrl+y redoes.
    In a multiline field, tab indents and enter keeps the indentation of the line.
    ctrl+c is left to the app: `return m, copy(m.field.copy())`.

    The history (`undo_stack`, `redo_stack`, `typing`) is not compared: two fields with the
    same text, cursor and selection are equal, whether typed or created ready.

    `value` is always a str. In a big text an edit does not copy it: the new `value` is put together when it is
    read. `content` is the text without that cost, for code that runs on every key or frame: it has only the length,
    slices and one-character searches of a str (`tuitela.core.patched`).
    """

    value: str = field(default_factory=str)  # no default in the class: a missing one is joined by __getattr__
    cursor: int = -1  # -1: end of the text
    multiline: bool = False
    max_length: int | None = None
    allowed: str | None = None  # regex of ONE accepted character, e.g. r"[0-9]" (digits only)
    anchor: int | None = None  # the other end of the selection (None: nothing selected)
    undo_stack: tuple[Step, ...] = field(default=(), compare=False, repr=False)
    redo_stack: tuple[Step, ...] = field(default=(), compare=False, repr=False)
    typing: bool = field(default=False, compare=False, repr=False)  # consecutive letters become a single step

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            if hasattr(type(self), "value"):  # a subclass with its own default, which would hide __getattr__
                object.__setattr__(self, "value", str(self.value))
            else:
                object.__setattr__(self, "_patched", self.__dict__.pop("value"))
        size = len(self.content)
        if self.cursor < 0 or self.cursor > size:
            object.__setattr__(self, "cursor", size)
        if self.anchor is not None:
            object.__setattr__(self, "anchor", clamp(self.anchor, 0, size))

    if not TYPE_CHECKING:  # it would hide misspelled names from the type checkers
        def __getattr__(self, name: str) -> Any:
            if name != "value" or "_patched" not in self.__dict__:
                raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")
            text = self.__dict__["_patched"]
            indexed = _lines.get(id(text))
            if indexed is not None and id(str(text)) not in _lines:
                _keep(indexed.joined())
            object.__setattr__(self, "value", str(text))
            return str(text)

    @property
    def content(self) -> Content:
        """The text as it is held: `value`, or a `Patched` that reads as it."""
        own = self.__dict__
        return own["value"] if "value" in own else own["_patched"]

    def set(self, **changes: Any) -> Field:
        changes.setdefault("value", self.content)  # `replace` would read `value`
        return super().set(**changes)

    @property
    def keeps(self) -> tuple[str, ...]:
        """Keys the field keeps from the App: a multiline field indents with tab instead of moving the focus."""
        return ("tab",) if self.multiline else ()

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
        return self.content[sel[0] : sel[1]] if sel else ""

    def copy(self) -> str:
        """The selected text ("" with no selection), for `tuitela.effects.copy`."""
        return self.selected_text

    def cut(self) -> tuple[Field, str]:
        """Remove the selection from the text: return (new field, cut text)."""
        sel = self.selection
        return (self._splice(*sel, ""), self.selected_text) if sel else (self, "")

    def select_all(self) -> Field:
        return self.set(anchor=0, cursor=len(self.content), typing=False)

    def clear(self) -> Field:
        return self._splice(0, len(self.content), "")

    def set_text(self, text: str, cursor: int = -1) -> Field:
        """Replace the whole text (undoable); cursor -1 goes to the end. Undo keeps only the part that changed."""
        old = self.value
        head = _same_start(old, text)
        tail = _same_end(old, text, min(len(old), len(text)) - head)
        changed = self._splice(head, len(old) - tail, text[head : len(text) - tail])
        return changed.set(cursor=len(text) if cursor < 0 else clamp(cursor, 0, len(text)))

    def paste(self, text: str) -> Field:
        """Insert pasted text at the cursor, replacing the selection (single line: line breaks become spaces)."""
        if not self.multiline:
            text = " ".join(text.splitlines())
        if self.allowed is not None:
            text = "".join(ch for ch in text if re.fullmatch(self.allowed, ch))
        start, end = self._span()
        if self.max_length is not None:
            text = text[: max(0, self.max_length - (len(self.content) - (end - start)))]
        return self._splice(start, end, text)

    def undo(self) -> Field:
        if not self.undo_stack:
            return self
        step = self.undo_stack[-1]
        back = step._replace(cursor=self.cursor)  # redo comes back here
        return self.set(value=_replayed(self.content, step.edits, back=True), cursor=step.cursor, anchor=None,
                        undo_stack=self.undo_stack[:-1], redo_stack=(*self.redo_stack, back), typing=False)

    def redo(self) -> Field:
        if not self.redo_stack:
            return self
        step = self.redo_stack[-1]
        back = step._replace(cursor=self.cursor)  # undo comes back here
        return self.set(value=_replayed(self.content, step.edits, back=False), cursor=step.cursor, anchor=None,
                        redo_stack=self.redo_stack[:-1], undo_stack=(*self.undo_stack, back), typing=False)

    def squash(self, since: int) -> Field:
        """The undo steps pushed since the history had `since` steps become one, so a change made of several edits
        undoes at once (the modal editor's `c`, an insert session)."""
        steps = self.undo_stack
        if len(steps) <= since + 1:
            return self
        edits = steps[since].edits
        for step in steps[since + 1 :]:
            for edit in step.edits:
                edits = _joined(edits, edit)
        return self.set(undo_stack=(*steps[:since], steps[since]._replace(edits=edits)))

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
        """Replace value[start:end] with `text`, keeping the edit for undo (`merge`: in the last step, when it
        continues that step's last edit)."""
        cursor = start + len(text)
        removed = self.content[start:end]
        if removed == text:
            return self.set(cursor=cursor, anchor=None, typing=False)
        undo = _pushed(self.undo_stack, Edit(start, removed, text), self.cursor, merge=merge)
        return self.set(value=_spliced(self.content, start, end, text), cursor=cursor, anchor=None, undo_stack=undo,
                        redo_stack=(), typing=False)

    def _fits(self, text: str) -> bool:
        """`text` may replace the selection: every character is allowed and the value stays within max_length."""
        start, end = self._span()
        if self.allowed is not None and not all(re.fullmatch(self.allowed, ch) for ch in text):
            return False
        return self.max_length is None or len(self.content) - (end - start) + len(text) <= self.max_length

    def _indentation(self) -> str:
        """The spaces and tabs that start the line of the cursor (or of the selection's start), up to there."""
        text, stop = self.content, self._span()[0]
        start = end = line_bounds(text, stop)[0]
        while end < stop and text[end] in " \t":
            end += 1
        return text[start:end]

    def _type(self, ch: str) -> Field:
        if not self._fits(ch):
            return self
        start, end = self._span()
        merge = self.typing and start == end  # continues the undo step of the word being typed
        return self._splice(start, end, ch, merge=merge).set(typing=not ch.isspace())

    def _target(self, base: str) -> int:
        """Where the cursor goes with the movement key `base` (without shift)."""
        c, text = self.cursor, self.content
        start, end = line_bounds(text, c) if self.multiline else (0, len(text))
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
        if not up and end == len(self.content):
            return end
        ls, le = line_bounds(self.content, start - 1 if up else end + 1)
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
        sel, c, text = self.selection, self.cursor, self.content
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
                return self._splice(line_bounds(text, c)[0] if self.multiline else 0, c, "")
            case "ctrl+a":
                return self.select_all()
            case "ctrl+z":
                return self.undo()
            case "ctrl+y":
                return self.redo()
            case "enter" if self.multiline:
                line = "\n" + self._indentation()
                return self._splice(*self._span(), line) if self._fits(line) else self
            case "tab" if self.multiline:
                return self._splice(*self._span(), TAB) if self._fits(TAB) else self
        return self


def _pushed(steps: tuple[Step, ...], edit: Edit, cursor: int, *, merge: bool) -> tuple[Step, ...]:
    """The undo steps with `edit` added: with `merge`, into the last step when it continues that step's last edit
    (the word being typed); otherwise as a new step that goes back to `cursor`."""
    if merge and steps:
        edits = _joined(steps[-1].edits, edit)
        if len(edits) == len(steps[-1].edits):
            return (*steps[:-1], steps[-1]._replace(edits=edits))
    return _history((*steps, Step((edit,), cursor)))


def _history(steps: tuple[Step, ...]) -> tuple[Step, ...]:
    """The newest undo steps within HISTORY_LIMIT and HISTORY_CHARS (the newest one always stays): huge edits
    keep fewer steps."""
    steps = steps[-HISTORY_LIMIT:]
    size = 0
    for i in range(len(steps) - 1, -1, -1):
        size += steps[i].size
        if size > HISTORY_CHARS and i < len(steps) - 1:
            return steps[i + 1 :]
    return steps


def _joined(edits: tuple[Edit, ...], edit: Edit) -> tuple[Edit, ...]:
    """`edits` followed by `edit`, made on the text they left. When `edit` touches the span the last edit inserted,
    the two become one edit; apart, they stay two."""
    s1, r1, i1 = edits[-1]
    s2, r2, i2 = edit
    e1, f2 = s1 + len(i1), s2 + len(r2)  # the span the last edit inserted, the span `edit` removes
    if s2 > e1 or f2 < s1:
        return (*edits, edit)
    lo = min(s1, s2)
    left = r2[: s1 - lo]  # what `edit` removed before the last edit's span, and after it
    right = r2[e1 - s2 :] if f2 > e1 else ""
    middle = left + i1 + right  # the text the two edits cover, between them
    return (*edits[:-1], Edit(lo, left + r1 + right, middle[: s2 - lo] + i2 + middle[f2 - lo :]))


def _replayed(value: Content, edits: tuple[Edit, ...], *, back: bool) -> Content:
    """`value` with `edits` made again, or undone (the last one first) with `back`."""
    for start, removed, inserted in reversed(edits) if back else edits:
        old, new = (inserted, removed) if back else (removed, inserted)
        value = _spliced(value, start, start + len(old), new)
    return value


def _same_start(a: str, b: str) -> int:
    """How many characters `a` and `b` share at their start (compared a block at a time, in C)."""
    most, i = min(len(a), len(b)), 0
    while i < most and a[i : i + SAME_BLOCK] == b[i : i + SAME_BLOCK]:
        i += SAME_BLOCK
    i = min(i, most)
    while i < most and a[i] == b[i]:
        i += 1
    return i


def _same_end(a: str, b: str, most: int) -> int:
    """How many characters, at most `most`, `a` and `b` share at their end."""
    i = 0
    while i < most:
        n = min(SAME_BLOCK, most - i)
        if a[len(a) - i - n : len(a) - i] != b[len(b) - i - n : len(b) - i]:
            break
        i += n
    while i < most and a[-i - 1] == b[-i - 1]:
        i += 1
    return i


def approach(value: float, target: float, rate: float = 0.2, epsilon: float = 0.001) -> float:
    """Move a fraction of the way to `target` (smooth animation on each tick)."""
    if abs(target - value) < epsilon:
        return target
    return value + (target - value) * rate
