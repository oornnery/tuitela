"""Pretty and Traceback: a Python value, or an exception, drawn indented and colored with the theme.

    Pretty(m)                     # a Model, dataclass, dict, list, tuple or set: one line when it fits
    Traceback(exc)                # the frames (file:line in function, the code line) and the error
"""

from __future__ import annotations

import os
import traceback
from dataclasses import fields, is_dataclass
from typing import Any

from ...render.buffer import Buffer
from ...render.node import Component, Node, Rect, Text
from ...render.style import StyleLike
from ...render.syntax import highlight_line
from ...render.text import str_width

Span = tuple[str, StyleLike]
Shape = tuple[tuple[Span, ...], tuple[tuple[tuple[Span, ...], Any], ...], tuple[Span, ...]]  # open, items, close

INDENT = 4  # columns a nested item goes in
MUTED = "$muted"
STRING = "$success"
NUMBER = "$warning"
CONSTANT = "italic $secondary"  # True, False, None
CLASS = "bold $primary"
FIELD = "$primary"
LOOP = "..."  # a container met again inside itself
FRAME_FILE = "$primary"
ERROR_NAME = "bold $error"
ERROR = "$error"
HEADER = "Traceback (most recent call last):"
CAUSE = "The above exception was the direct cause of the following exception:"
CONTEXT = "During handling of the above exception, another exception occurred:"


def _scalar(obj: Any) -> tuple[Span, ...]:
    if obj is None or isinstance(obj, bool):
        return ((repr(obj), CONSTANT),)
    if isinstance(obj, (str, bytes)):
        return ((repr(obj), STRING),)
    if isinstance(obj, (int, float, complex)):
        return ((repr(obj), NUMBER),)
    return ((repr(obj), ""),)


def _named(name: str, pairs: Any) -> Shape:
    """`Name(field=value, ...)`: a dataclass, a Model or a named tuple."""
    items = tuple((((field, FIELD), ("=", MUTED)), value) for field, value in pairs)
    return ((name, CLASS), ("(", MUTED)), items, ((")", MUTED),)


def _collection(obj: Any) -> Shape | None:
    """A list, tuple or non-empty set: its brackets and its items (a set sorted, so it always reads the same)."""
    if isinstance(obj, list):
        return (("[", MUTED),), tuple(((), item) for item in obj), (("]", MUTED),)
    if isinstance(obj, tuple):
        trailing = "," if len(obj) == 1 else ""
        return (("(", MUTED),), tuple(((), item) for item in obj), ((trailing, MUTED), (")", MUTED))
    if isinstance(obj, (set, frozenset)) and obj:
        name = "" if type(obj) is set else f"{type(obj).__name__}("
        items = tuple(((), item) for item in sorted(obj, key=repr))
        return ((name, CLASS), ("{", MUTED)), items, (("}", MUTED), (")" if name else "", MUTED))
    return None


def _shape(obj: Any) -> Shape | None:
    """How a container opens, its items (what goes before each value, and the value) and how it closes; None for
    a value drawn as its repr."""
    if is_dataclass(obj) and not isinstance(obj, type):
        return _named(type(obj).__name__, ((f.name, getattr(obj, f.name)) for f in fields(obj) if f.repr))
    if isinstance(obj, tuple) and hasattr(obj, "_fields"):
        return _named(type(obj).__name__, zip(obj._fields, obj, strict=True))
    if isinstance(obj, dict):
        items = tuple(((*_flat(key, frozenset()), (": ", MUTED)), value) for key, value in obj.items())
        return (("{", MUTED),), items, (("}", MUTED),)
    return _collection(obj)


def _flat(obj: Any, seen: frozenset[int]) -> tuple[Span, ...]:
    """The value on one line, as its repr reads, colored."""
    shape = _shape(obj)
    if shape is None:
        return _scalar(obj)
    opening, items, closing = shape
    if id(obj) in seen:
        return (*opening, (LOOP, MUTED), *closing)
    inner, out = seen | {id(obj)}, list(opening)
    for i, (prefix, value) in enumerate(items):
        if i:
            out.append((", ", MUTED))
        out += [*prefix, *_flat(value, inner)]
    return (*out, *closing)


def _width(spans: tuple[Span, ...] | list[Span]) -> int:
    return sum(str_width(text) for text, _ in spans)


def _lines(obj: Any, seen: frozenset[int], room: int) -> list[list[Span]]:
    """The value as lines: one when it fits in `room` columns, else one item a line, indented."""
    flat = _flat(obj, seen)
    shape = _shape(obj)
    if shape is None or id(obj) in seen or not shape[1] or _width(flat) <= room:
        return [list(flat)]
    opening, items, closing = shape
    inner, out = seen | {id(obj)}, [list(opening)]
    for i, (prefix, value) in enumerate(items):
        child = _lines(value, inner, room - INDENT - _width(prefix))
        child[0] = [*prefix, *child[0]]
        if i < len(items) - 1:
            child[-1].append((",", MUTED))
        out += [[(" " * INDENT, ""), *line] for line in child]
    return [*out, [span for span in closing if span[0] != ","]]


def _join(lines: list[list[Span]]) -> list[Span]:
    """The spans of all the lines, with a line break between two."""
    out: list[Span] = []
    for i, line in enumerate(lines):
        if i:
            out.append(("\n", ""))
        out += [span for span in line if span[0]]
    return out


class Pretty(Node):
    """A Python value drawn like its repr, colored by kind (strings, numbers, constants, names): dicts, lists,
    tuples, sets, dataclasses, Models and named tuples, nested at any depth. A container whose one-line form is
    wider than the room it gets is drawn one item a line, indented.

        Pretty(m.settings)          Pretty({"user": "ana", "roles": ("admin", "dev")})
    """

    inert = True
    __slots__ = ("_texts", "value")

    def __init__(self, value: Any, *, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.value = value
        self._texts: dict[int, Text] = {}  # the text laid out for each width it was asked for

    def _text(self, width: int) -> Text:
        if width not in self._texts:
            self._texts[width] = Text(*_join(_lines(self.value, frozenset(), width)), style=self.style)
        return self._texts[width]

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._text(max_w).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._text(rect.w).render(buf, rect)


def _chain(exc: BaseException) -> list[tuple[BaseException, str | None]]:
    """The exception and the ones that led to it, the first cause first, each with the line that leads to the
    next one (None for the last)."""
    out: list[tuple[BaseException, str | None]] = [(exc, None)]
    seen, current = {id(exc)}, exc
    while True:
        cause = current.__cause__
        linked = cause if cause is not None else None if current.__suppress_context__ else current.__context__
        if linked is None or id(linked) in seen:
            return out[::-1]
        seen.add(id(linked))
        out.append((linked, CAUSE if cause is not None else CONTEXT))
        current = linked


def _short(path: str) -> str:
    """A path inside the current folder from there: frames of the app's own code read short."""
    try:
        relative = os.path.relpath(path)
    except ValueError:  # another drive
        return path
    return path if relative.startswith("..") else relative


def _frames(exc: BaseException) -> list[list[Span]]:
    """The header and two lines per frame: where it is, then its code line highlighted."""
    lines: list[list[Span]] = [[(HEADER, MUTED)]] if exc.__traceback__ is not None else []
    for frame in traceback.extract_tb(exc.__traceback__):
        lines.append([("  ", ""), (_short(frame.filename), FRAME_FILE), (":", MUTED), (str(frame.lineno), NUMBER),
                      (" in ", MUTED), (frame.name, "bold")])
        code = (frame.line or "").strip()
        if code:
            lines.append([("    ", ""), *((text, style) for text, style in highlight_line(code, "python"))])
    message = str(exc)
    lines.append([(type(exc).__qualname__, ERROR_NAME), (f": {message}" if message else "", ERROR)])
    return lines


class Traceback(Component):
    """An exception as Python prints it, colored: each frame as file:line in function with its code line
    highlighted, the error in $error, and the exceptions that caused it before it.

        except OSError as exc:
            return m.set(failure=exc)          # in update; in the view: Traceback(m.failure)
    """

    __slots__ = ("exc",)

    def __init__(self, exc: BaseException, *, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.exc = exc

    def build(self) -> Text:
        lines: list[list[Span]] = []
        for exc, link in _chain(self.exc):
            lines += _frames(exc)
            if link is not None:
                lines += [[], [(link, MUTED)], []]
        return Text(*_join(lines), style=self.style)
