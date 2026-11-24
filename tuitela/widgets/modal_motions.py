"""Motions and text objects of the modal editor (`tuitela.widgets.modal_editor`), as data-driven tables.

    MOTIONS[("w",)].fn(state, cursor, count, "")       # where "w" takes the cursor
    TEXT_OBJECTS["("](text, cursor, True)              # the [start, end) of "i("

A motion function receives the editor state (it reads `text`, `column`, `rows`, `last_find`, `search`), the
cursor, the count (None when not typed) and the character of f/t/F/T; it returns the target or None.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..core.state import Field, _line_bounds, clamp

EXCLUSIVE, INCLUSIVE, LINEWISE = "exclusive", "inclusive", "linewise"
NAMED_KEYS = frozenset({"left", "right", "up", "down", "home", "end", "esc", "enter", "backspace", "delete",
                        "tab", "pgup", "pgdn"})
BRACKETS = {"(": ")", "[": "]", "{": "}"}
CLOSERS = {v: k for k, v in BRACKETS.items()}


@dataclass(frozen=True)
class Motion:
    """Where the cursor goes: `fn(state, cursor, count or None, char)` returns a position (None: no move).
    `column`: "set" (remember the column), "keep" (j/k keep it) or "end" ($)."""

    fn: Callable[[Any, int, int | None, str], int | None]
    kind: str = EXCLUSIVE
    takes_char: bool = False
    column: str = "set"



def key_seq(keys: str) -> tuple[str, ...]:
    return (keys,) if keys in NAMED_KEYS or "+" in keys else tuple(keys)


def _cls(ch: str) -> int:
    """0 blank, 1 word character, 2 punctuation (Vim's small words)."""
    return 0 if ch.isspace() else 1 if ch.isalnum() or ch == "_" else 2


def line_no(t: str, i: int) -> int:
    return t.count("\n", 0, i)


def nth_line(t: str, n: int) -> int:
    """Start of line n (0-based; past the end: the last line)."""
    start = 0
    for _ in range(n):
        nl = t.find("\n", start)
        if nl < 0:
            return start
        start = nl + 1
    return start


def first_blank(t: str, i: int) -> int:
    """First non-blank character of the line of i."""
    start, end = _line_bounds(t, i)
    j = start
    while j < end and t[j] in " \t":
        j += 1
    return j


def _empty_line(t: str, i: int) -> bool:
    return i < len(t) and t[i] == "\n" and (i == 0 or t[i - 1] == "\n")


def clamp_normal(t: str, c: int) -> int:
    """In normal mode the cursor sits on a character, never on the line break."""
    c = clamp(c, 0, len(t))
    start, end = _line_bounds(t, c)
    return max(start, min(c, end - 1))


def swap_case(text: str) -> str:
    return "".join(ch.lower() if ch.isupper() else ch.upper() for ch in text)


def replace_span(f: Field, a: int, b: int, text: str) -> Field:
    """Replace [a, b) with `text` as one undo step that brings the cursor back to `a`."""
    return f.set(anchor=b, cursor=a, typing=False).paste(text)


# ---------------------------------------------------------------- motions


def _left(s, c, n, ch):
    return max(_line_bounds(s.text, c)[0], c - (n or 1))


def _right(s, c, n, ch):
    return min(_line_bounds(s.text, c)[1], c + (n or 1))


def vertical(s, c: int, delta: int) -> int:
    t = s.text
    start = nth_line(t, clamp(line_no(t, c) + delta, 0, t.count("\n")))
    end = _line_bounds(t, start)[1]
    return min(start + s.column, max(start, end - 1))


def _down(s, c, n, ch):
    return vertical(s, c, n or 1)


def _up(s, c, n, ch):
    return vertical(s, c, -(n or 1))


def _half_down(s, c, n, ch):
    return vertical(s, c, n or max(1, s.rows // 2))


def _half_up(s, c, n, ch):
    return vertical(s, c, -(n or max(1, s.rows // 2)))


def _line_start(s, c, n, ch):
    return _line_bounds(s.text, c)[0]


def _first_char(s, c, n, ch):
    return first_blank(s.text, c)


def _line_end(s, c, n, ch):
    t = s.text
    start, end = _line_bounds(t, vertical(s, c, (n or 1) - 1) if n and n > 1 else c)
    return max(start, end - 1)


def goto_line(s, c, n, ch):
    t = s.text
    return first_blank(t, nth_line(t, (n or 1) - 1))


def _goto_last(s, c, n, ch):
    t = s.text
    return first_blank(t, nth_line(t, n - 1 if n else t.count("\n")))


def word_forward(t: str, i: int) -> int:
    n, start = len(t), i
    if i < n and _cls(t[i]):
        kind = _cls(t[i])
        while i < n and _cls(t[i]) == kind:
            i += 1
    while i < n and t[i].isspace() and not (i > start and _empty_line(t, i)):
        i += 1
    return i


def word_end(t: str, i: int) -> int:
    n = len(t)
    i += 1
    while i < n and t[i].isspace():
        i += 1
    if i >= n:
        return max(0, n - 1)
    kind = _cls(t[i])
    while i + 1 < n and _cls(t[i + 1]) == kind:
        i += 1
    return i


def _word_back(t: str, i: int) -> int:
    i -= 1
    while i > 0 and t[i].isspace() and not _empty_line(t, i):
        i -= 1
    if i <= 0:
        return 0
    kind = _cls(t[i])
    while i > 0 and _cls(t[i - 1]) == kind:
        i -= 1
    return i


def repeated(step: Callable[[str, int], int]):
    def fn(s, c, n, ch):
        for _ in range(n or 1):
            c = step(s.text, c)
        return c
    return fn


def _blank(line: str) -> bool:
    return not line.strip()


def _paragraph(forward: bool):
    def fn(s, c, n, ch):
        lines = s.text.split("\n")
        i, step = line_no(s.text, c), 1 if forward else -1
        for _ in range(n or 1):  # leave the blank lines around, cross the paragraph, stop on the next blank line
            while 0 <= i < len(lines) and _blank(lines[i]):
                i += step
            while 0 <= i < len(lines) and not _blank(lines[i]):
                i += step
        if i >= len(lines):
            return len(s.text)
        return nth_line(s.text, max(0, i))
    return fn


def _match_bracket(s, c, n, ch):
    t = s.text
    end = _line_bounds(t, c)[1]
    i = next((j for j in range(c, end) if t[j] in BRACKETS or t[j] in CLOSERS), None)
    if i is None:
        return None
    if t[i] in BRACKETS:
        return _scan(t, i, t[i], BRACKETS[t[i]], 1)
    return _scan(t, i, t[i], CLOSERS[t[i]], -1)


def _scan(t: str, i: int, same: str, other: str, step: int) -> int | None:
    """Position of the bracket `other` that balances the one at i, scanning in `step` direction."""
    depth = 0
    while 0 <= i < len(t):
        depth += (t[i] == same) - (t[i] == other)
        if depth == 0:
            return i
        i += step
    return None


def _find_char(t: str, c: int, n: int, ch: str, kind: str, again: bool = False) -> int | None:
    """f/t/F/T on the current line; `again` (; and ,) skips the character right next to the cursor after t/T."""
    forward, till = kind in "ft", kind in "tT"
    start, end = _line_bounds(t, c)
    i = c + (1 if forward else -1) if till and again else c
    for _ in range(n):
        i = t.find(ch, i + 1, end) if forward else t.rfind(ch, start, max(start, i))
        if i < 0:
            return None
    if not till:
        return i
    return i - 1 if forward else i + 1


def _finder(kind: str):
    def fn(s, c, n, ch):
        return _find_char(s.text, c, n or 1, ch, kind)
    return fn


def _find_again(reverse: bool):
    def fn(s, c, n, ch):
        if not s.last_find:
            return None
        kind, char = s.last_find
        return _find_char(s.text, c, n or 1, char, kind.swapcase() if reverse else kind, again=True)
    return fn


def search_text(t: str, c: int, text: str, back: bool) -> int | None:
    if not text:
        return None
    i = t.rfind(text, 0, c + len(text) - 1) if back else t.find(text, c + 1)
    if i < 0:
        i = t.rfind(text) if back else t.find(text)
    return i if i >= 0 else None


def _search_again(reverse: bool):
    def fn(s, c, n, ch):
        for _ in range(n or 1):
            found = search_text(s.text, c, s.search, s.search_back != reverse)
            if found is None:
                return None
            c = found
        return c
    return fn


MOTIONS: dict[tuple[str, ...], Motion] = {key_seq(k): m for k, m in {
    "h": Motion(_left), "left": Motion(_left), "backspace": Motion(_left),
    "l": Motion(_right), "right": Motion(_right), " ": Motion(_right),
    "j": Motion(_down, LINEWISE, column="keep"), "down": Motion(_down, LINEWISE, column="keep"),
    "k": Motion(_up, LINEWISE, column="keep"), "up": Motion(_up, LINEWISE, column="keep"),
    "ctrl+d": Motion(_half_down, LINEWISE, column="keep"), "ctrl+u": Motion(_half_up, LINEWISE, column="keep"),
    "w": Motion(repeated(word_forward)), "b": Motion(repeated(_word_back)),
    "e": Motion(repeated(word_end), INCLUSIVE),
    "0": Motion(_line_start), "home": Motion(_line_start), "^": Motion(_first_char),
    "$": Motion(_line_end, INCLUSIVE, column="end"), "end": Motion(_line_end, INCLUSIVE, column="end"),
    "gg": Motion(goto_line, LINEWISE), "G": Motion(_goto_last, LINEWISE),
    "}": Motion(_paragraph(True)), "{": Motion(_paragraph(False)),
    "%": Motion(_match_bracket, INCLUSIVE),
    "f": Motion(_finder("f"), INCLUSIVE, True), "t": Motion(_finder("t"), INCLUSIVE, True),
    "F": Motion(_finder("F"), EXCLUSIVE, True), "T": Motion(_finder("T"), EXCLUSIVE, True),
    ";": Motion(_find_again(False), INCLUSIVE), ",": Motion(_find_again(True), INCLUSIVE),
    "n": Motion(_search_again(False)), "N": Motion(_search_again(True)),
}.items()}


# ---------------------------------------------------------------- text objects


def word_object(t: str, c: int, inner: bool) -> tuple[int, int] | None:
    start, end = _line_bounds(t, c)
    if start == end:
        return None
    kind = _cls(t[c])
    a, b = c, c + 1
    while a > start and _cls(t[a - 1]) == kind:
        a -= 1
    while b < end and _cls(t[b]) == kind:
        b += 1
    if inner:
        return a, b
    if kind == 0:  # "aw" on blanks: the blanks and the next word
        word = word_object(t, b, True) if b < end else None
        return a, word[1] if word else b
    after = b
    while after < end and t[after] in " \t":
        after += 1
    if after > b:
        return a, after
    while a > start and t[a - 1] in " \t":
        a -= 1
    return a, b


def _quote_object(quote: str):
    def fn(t: str, c: int, inner: bool) -> tuple[int, int] | None:
        start, end = _line_bounds(t, c)
        spots = [i for i in range(start, end) if t[i] == quote]
        pairs = list(zip(spots[::2], spots[1::2], strict=False))  # an odd quote out has no pair
        pair = next((p for p in pairs if p[0] <= c <= p[1]), None) or next((p for p in pairs if p[0] > c), None)
        if pair is None:
            return None
        return (pair[0] + 1, pair[1]) if inner else (pair[0], pair[1] + 1)
    return fn


def _bracket_object(opener: str):
    closer = BRACKETS[opener]

    def fn(t: str, c: int, inner: bool) -> tuple[int, int] | None:
        here = t[c] if c < len(t) else ""
        if here == opener:
            start: int | None = c
        elif here == closer:
            start = _scan(t, c, closer, opener, -1)
        else:
            start = _scan_open(t, c, opener)
        if start is None:
            return None
        stop = _scan(t, start, opener, closer, 1)
        if stop is None:
            return None
        if not inner:
            return start, stop + 1
        first, last = start + 1, stop
        if first < last and t[first] == "\n":  # a block over whole lines: keep the brackets' own lines
            first += 1
            closing_line = _line_bounds(t, stop)[0]
            last = closing_line if not t[closing_line:stop].strip() and closing_line >= first else last
        return first, last
    return fn


def _scan_open(t: str, c: int, opener: str) -> int | None:
    """The unbalanced `opener` before c (the bracket that encloses it)."""
    closer, depth = BRACKETS[opener], 0
    for i in range(min(c, len(t)) - 1, -1, -1):
        depth += (t[i] == closer) - (t[i] == opener)
        if depth < 0:
            return i
    return None


TEXT_OBJECTS: dict[str, Callable[[str, int, bool], tuple[int, int] | None]] = {
    "w": word_object, '"': _quote_object('"'), "'": _quote_object("'"), "`": _quote_object("`"),
    "(": _bracket_object("("), ")": _bracket_object("("), "b": _bracket_object("("),
    "[": _bracket_object("["), "]": _bracket_object("["),
    "{": _bracket_object("{"), "}": _bracket_object("{"), "B": _bracket_object("{"),
}
