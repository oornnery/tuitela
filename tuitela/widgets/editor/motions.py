"""Motions, text objects and simple edits of the modal editor (`tuitela.widgets.editor.modal`), as data-driven
tables, with the key parsing helpers (`keys_of`, `count_prefix`, `lookup`).

    MOTIONS[("w",)].fn(state, cursor, count, "")       # where "w" takes the cursor
    TEXT_OBJECTS["("](text, cursor, True)              # the [start, end) of "i("

A motion function receives the editor state (it reads `text` or `content`, `column`, `rows`, `top`, `last_find`,
`search`, `marks`), the cursor, the count (None when not typed) and the character of f/t/F/T, ' and `; it returns
the target or None. A motion with `jump` sets the "'" mark (the position before the jump) first.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from ...core.patched import Content
from ...core.state import Field, clamp, line_bounds, lines_of

EXCLUSIVE, INCLUSIVE, LINEWISE = "exclusive", "inclusive", "linewise"
NORMAL, INSERT, VISUAL, VISUAL_LINE, VISUAL_BLOCK, COMMAND = (
    "normal", "insert", "visual", "visual-line", "visual-block", "command")
VISUAL_MODES = (VISUAL, VISUAL_LINE, VISUAL_BLOCK)
NAMED_KEYS = frozenset({"left", "right", "up", "down", "home", "end", "esc", "enter", "backspace", "delete",
                        "tab", "pgup", "pgdn"})
BRACKETS = {"(": ")", "[": "]", "{": "}"}
CLOSERS = {v: k for k, v in BRACKETS.items()}
TOKENS = {"esc": "esc", "enter": "enter", "cr": "enter", "bs": "backspace", "tab": "tab", "space": " ", "lt": "<",
          "del": "delete"}
_TOKEN = re.compile(r"<([^<>\s]+)>|(.)", re.DOTALL)
INCOMPLETE = object()  # the keys so far start a command: wait for more


@dataclass(frozen=True)
class Motion:
    """Where the cursor goes: `fn(state, cursor, count or None, char)` returns a position (None: no move).
    `column`: "set" (remember the column), "keep" (j/k keep it) or "end" ($). `jump`: '' comes back here."""

    fn: Callable[[Any, int, int | None, str], int | None]
    kind: str = EXCLUSIVE
    takes_char: bool = False
    column: str = "set"
    jump: bool = False


def key_seq(keys: str) -> tuple[str, ...]:
    return (keys,) if keys in NAMED_KEYS or "+" in keys else tuple(keys)


def keys_of(text: str) -> tuple[str, ...]:
    """Key names from a string: plain characters, `<esc>`, `<enter>`/`<cr>`, `<bs>`, `<tab>`, `<space>`, `<lt>`,
    `<c-r>` (ctrl+r) or any key name between brackets (`<up>`, `<ctrl+d>`). A line break is enter."""
    out = []
    for token, ch in _TOKEN.findall(text):
        if not token:
            out.append("enter" if ch == "\n" else ch)
            continue
        low = token.lower()
        out.append(f"ctrl+{low[2:]}" if low.startswith("c-") else TOKENS.get(low, low))
    return tuple(out)


def count_prefix(keys: tuple[str, ...]) -> tuple[int | None, int]:
    """The count at the start of `keys` and where it ends ("0" alone is a motion)."""
    i = 0
    while i < len(keys) and keys[i].isdigit() and len(keys[i]) == 1 and (i or keys[i] != "0"):
        i += 1
    return (int("".join(keys[:i])) if i else None), i


def lookup(table: dict, keys: tuple[str, ...]) -> Any:
    """(entry, char) for the keys, INCOMPLETE when they start an entry, None when nothing matches."""
    for seq, entry in table.items():
        if keys[: len(seq)] != seq:
            continue
        extra = keys[len(seq):]
        if not entry.takes_char:
            return (entry, "") if not extra else None
        if not extra:
            return INCOMPLETE
        return (entry, extra[0]) if len(extra) == 1 and len(extra[0]) == 1 else None
    return INCOMPLETE if any(seq[: len(keys)] == keys for seq in table) else None


def times(a: int | None, b: int | None) -> int | None:
    return None if a is None and b is None else (a or 1) * (b or 1)


def _cls(ch: str) -> int:
    """0 blank, 1 word character, 2 punctuation (Vim's small words)."""
    return 0 if ch.isspace() else 1 if ch.isalnum() or ch == "_" else 2


def big_cls(ch: str) -> int:
    """0 blank, 1 anything else (Vim's WORDs: W B E gE)."""
    return 0 if ch.isspace() else 1


def line_no(t: Content, i: int) -> int:
    return lines_of(t).line_of(i)


def nth_line(t: Content, n: int) -> int:
    """Start of line n (0-based; past the end: the last line)."""
    return lines_of(t).start(n)


def last_line(t: Content) -> int:
    return lines_of(t).count - 1


def first_blank(t: Content, i: int) -> int:
    """First non-blank character of the line of i."""
    start, end = line_bounds(t, i)
    j = start
    while j < end and t[j] in " \t":
        j += 1
    return j


def _empty_line(t: str, i: int) -> bool:
    return i < len(t) and t[i] == "\n" and (i == 0 or t[i - 1] == "\n")


def clamp_normal(t: Content, c: int) -> int:
    """In normal mode the cursor sits on a character, never on the line break."""
    c = clamp(c, 0, len(t))
    start, end = line_bounds(t, c)
    return max(start, min(c, end - 1))


def swap_case(text: str) -> str:
    return "".join(ch.lower() if ch.isupper() else ch.upper() for ch in text)


def replace_span(f: Field, a: int, b: int, text: str) -> Field:
    """Replace [a, b) with `text` as one undo step that brings the cursor back to `a`."""
    return f.set(anchor=b, cursor=a, typing=False).paste(text)


# ---------------------------------------------------------------- motions


def _left(s, c, n, ch):
    return max(line_bounds(s.content, c)[0], c - (n or 1))


def _right(s, c, n, ch):
    return min(line_bounds(s.content, c)[1], c + (n or 1))


def vertical(s, c: int, delta: int) -> int:
    t = s.content
    start = nth_line(t, clamp(line_no(t, c) + delta, 0, last_line(t)))
    end = line_bounds(t, start)[1]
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
    return line_bounds(s.content, c)[0]


def _first_char(s, c, n, ch):
    return first_blank(s.content, c)


def _line_end(s, c, n, ch):
    t = s.text
    start, end = line_bounds(t, vertical(s, c, (n or 1) - 1) if n and n > 1 else c)
    return max(start, end - 1)


def goto_line(s, c, n, ch):
    t = s.text
    return first_blank(t, nth_line(t, (n or 1) - 1))


def _goto_last(s, c, n, ch):
    t = s.text
    return first_blank(t, nth_line(t, n - 1 if n else last_line(t)))


def word_forward(t: str, i: int, cls: Callable[[str], int] = _cls) -> int:
    n, start = len(t), i
    if i < n and cls(t[i]):
        kind = cls(t[i])
        while i < n and cls(t[i]) == kind:
            i += 1
    while i < n and t[i].isspace() and not (i > start and _empty_line(t, i)):
        i += 1
    return i


def word_end(t: str, i: int, cls: Callable[[str], int] = _cls) -> int:
    n = len(t)
    i += 1
    while i < n and t[i].isspace():
        i += 1
    if i >= n:
        return max(0, n - 1)
    kind = cls(t[i])
    while i + 1 < n and cls(t[i + 1]) == kind:
        i += 1
    return i


def _word_back(t: str, i: int, cls: Callable[[str], int] = _cls) -> int:
    i -= 1
    while i > 0 and t[i].isspace() and not _empty_line(t, i):
        i -= 1
    if i <= 0:
        return 0
    kind = cls(t[i])
    while i > 0 and cls(t[i - 1]) == kind:
        i -= 1
    return i


def _end_back(t: str, i: int, cls: Callable[[str], int] = _cls) -> int:
    """ge: the end of the previous word (an empty line counts as one)."""
    if not t or i <= 0:
        return 0
    i = min(i, len(t) - 1)
    kind = cls(t[i])
    if kind:
        while i > 0 and cls(t[i]) == kind:
            i -= 1
    else:
        i -= 1
    while i > 0 and t[i].isspace() and not _empty_line(t, i):
        i -= 1
    return i


def _screen_line(where: str):
    """H, M, L: a line of the visible rows (`top` and `rows` of the state)."""
    def fn(s, c, n, ch):
        t = s.text
        last = min(last_line(t), s.top + max(1, s.rows) - 1)
        line = {"H": min(s.top + (n or 1) - 1, last), "L": max(s.top, last - (n or 1) + 1),
                "M": (s.top + last) // 2}[where]
        return first_blank(t, nth_line(t, line))
    return fn


def mark_at(marks: tuple, name: str) -> tuple[int, int] | None:
    """(line, column) of mark `name` (` is the same as ')."""
    name = "'" if name == "`" else name
    return next(((line, col) for key, line, col in marks if key == name), None)


def _to_mark(exact: bool):
    """'a goes to the first non-blank of the mark's line, `a to its exact position."""
    def fn(s, c, n, ch):
        t, pos = s.text, mark_at(s.marks, ch)
        if pos is None or pos[0] > last_line(t):
            return None
        start = nth_line(t, pos[0])
        if not exact:
            return first_blank(t, start)
        return min(start + pos[1], max(start, line_bounds(t, start)[1] - 1))
    return fn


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
    end = line_bounds(t, c)[1]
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
    start, end = line_bounds(t, c)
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
    "e": Motion(repeated(word_end), INCLUSIVE), "ge": Motion(repeated(_end_back), INCLUSIVE),
    "W": Motion(repeated(partial(word_forward, cls=big_cls))), "B": Motion(repeated(partial(_word_back, cls=big_cls))),
    "E": Motion(repeated(partial(word_end, cls=big_cls)), INCLUSIVE),
    "gE": Motion(repeated(partial(_end_back, cls=big_cls)), INCLUSIVE),
    "0": Motion(_line_start), "home": Motion(_line_start), "^": Motion(_first_char),
    "$": Motion(_line_end, INCLUSIVE, column="end"), "end": Motion(_line_end, INCLUSIVE, column="end"),
    "gg": Motion(goto_line, LINEWISE, jump=True), "G": Motion(_goto_last, LINEWISE, jump=True),
    "}": Motion(_paragraph(True), jump=True), "{": Motion(_paragraph(False), jump=True),
    "%": Motion(_match_bracket, INCLUSIVE, jump=True),
    "H": Motion(_screen_line("H"), LINEWISE, jump=True), "M": Motion(_screen_line("M"), LINEWISE, jump=True),
    "L": Motion(_screen_line("L"), LINEWISE, jump=True),
    "'": Motion(_to_mark(False), LINEWISE, True, jump=True), "`": Motion(_to_mark(True), EXCLUSIVE, True, jump=True),
    "f": Motion(_finder("f"), INCLUSIVE, True), "t": Motion(_finder("t"), INCLUSIVE, True),
    "F": Motion(_finder("F"), EXCLUSIVE, True), "T": Motion(_finder("T"), EXCLUSIVE, True),
    ";": Motion(_find_again(False), INCLUSIVE), ",": Motion(_find_again(True), INCLUSIVE),
    "n": Motion(_search_again(False), jump=True), "N": Motion(_search_again(True), jump=True),
}.items()}


# ---------------------------------------------------------------- text objects


def word_object(t: str, c: int, inner: bool) -> tuple[int, int] | None:
    start, end = line_bounds(t, c)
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
    return _with_blanks(t, a, b, start, end)


def _with_blanks(t: str, a: int, b: int, start: int, end: int) -> tuple[int, int]:
    """The word t[a:b] with the blanks after it or, when there are none, the ones before it (a line's bounds
    are `start` and `end`)."""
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
        start, end = line_bounds(t, c)
        spots = [i for i in range(start, end) if t[i] == quote]
        pairs = list(zip(spots[::2], spots[1::2], strict=False))  # an odd quote out has no pair
        pair = next((p for p in pairs if p[0] <= c <= p[1]), None) or next((p for p in pairs if p[0] > c), None)
        if pair is None:
            return None
        return (pair[0] + 1, pair[1]) if inner else (pair[0], pair[1] + 1)
    return fn


def _bracket_object(opener: str):
    return partial(_bracket, opener=opener)


def _bracket(t: str, c: int, inner: bool, *, opener: str) -> tuple[int, int] | None:
    """The pair of brackets around position `c` (`opener` says which kind), with or without the brackets."""
    closer = BRACKETS[opener]
    here = t[c] if c < len(t) else ""
    if here == opener:
        start: int | None = c
    elif here == closer:
        start = _scan(t, c, closer, opener, -1)
    else:
        start = _scan_open(t, c, opener)
    stop = _scan(t, start, opener, closer, 1) if start is not None else None
    if start is None or stop is None:
        return None
    return _inside(t, start, stop) if inner else (start, stop + 1)


def _inside(t: str, start: int, stop: int) -> tuple[int, int]:
    """What is between the brackets at `start` and `stop`."""
    first, last = start + 1, stop
    if first < last and t[first] == "\n":  # a block over whole lines: keep the brackets' own lines
        first += 1
        closing_line = line_bounds(t, stop)[0]
        last = closing_line if not t[closing_line:stop].strip() and closing_line >= first else last
    return first, last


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


# ---------------------------------------------------------------- simple edits: fn(state, count or None, char)


def insert_at(where: Callable[[str, int], int]):
    def fn(s, n, ch):
        return s.set(mode=INSERT, buffer=s.buffer.set(cursor=where(s.text, s.cursor), typing=False))
    return fn


def after_cursor(t: str, c: int) -> int:
    return min(c + 1, line_bounds(t, c)[1])


def open_line(below: bool):
    def fn(s, n, ch):
        start, end = line_bounds(s.text, s.cursor)
        at = end if below else start
        buf = replace_span(s.buffer, at, at, "\n")
        buf = buf if below else buf.set(cursor=start)
        return s.set(mode=INSERT, buffer=buf)
    return fn


def replace_char(s, n, ch):
    t, c, times = s.text, s.cursor, n or 1
    if c + times > line_bounds(t, c)[1]:
        return s
    return s.set(buffer=replace_span(s.buffer, c, c + times, ch * times).set(cursor=c + times - 1))


def toggle_case(s, n, ch):
    t, c = s.text, s.cursor
    end = min(c + (n or 1), line_bounds(t, c)[1])
    if end <= c:
        return s
    return s.set(buffer=replace_span(s.buffer, c, end, swap_case(t[c:end])).set(cursor=end))


def join_lines(spaces: bool):
    """J joins with one space (dropping the next line's indent); gJ joins as is."""
    def fn(s, n, ch):
        buf = s.buffer
        for _ in range(max(1, (n or 2) - 1)):
            t = buf.value
            end = line_bounds(t, buf.cursor)[1]
            if end >= len(t):
                break
            j = end + 1
            while spaces and j < len(t) and t[j] in " \t":
                j += 1
            glue = "" if not spaces or j >= len(t) or t[j] in "\n)" or (end and t[end - 1] == " ") else " "
            buf = replace_span(buf, end, j, glue).set(cursor=end)
        return s.set(buffer=buf)
    return fn


def undo_steps(s, n, ch):
    buf = s.buffer
    for _ in range(n or 1):
        buf = buf.undo()
    return s.set(buffer=buf, message="already at oldest change" if buf is s.buffer else "")


def redo_steps(s, n, ch):
    buf = s.buffer
    for _ in range(n or 1):
        buf = buf.redo()
    return s.set(buffer=buf)
