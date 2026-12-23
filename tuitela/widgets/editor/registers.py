"""Registers, marks, macros and block selections of the modal editor (`tuitela.widgets.editor.modal`).

    keep(state, "text", CHAR, yank=True)    # a yank or delete lands where Vim puts it ("0, "1-"9, "-, "a-"z, "_)
    fetch(state, "a")                        # ("text", CHAR), or None when empty
    follow(marks, old_text, new_text)        # marks moved by the lines inserted or deleted in between
    key_text(("d", "w", "esc"))              # "dw<esc>": a macro as register text (`keys_of` reads it back)

Registers are (name, text, kind) tuples in `state.registers`, in Vim's order; the unnamed one stays in
`state.register` / `linewise` / `blockwise`. Marks are (name, line, column) tuples; "'" is the position before the
last jump. A block is (first line, last line, first column, end column or None for "to the line ends"); its columns
count code points, not cells.
"""

from __future__ import annotations

from string import ascii_letters, ascii_lowercase, digits
from typing import Any

from ...core.keys import Key
from ...core.patched import Content
from ...core.state import Lines, line_bounds, lines_of
from .motions import (
    INSERT,
    NORMAL,
    VISUAL_BLOCK,
    first_blank,
    keys_of,
    line_no,
    nth_line,
    replace_span,
    swap_case,
)

CHAR, LINE, BLOCK = "char", "line", "block"
MACRO_DEPTH = 50  # macros calling macros stop here (a macro that calls itself would never end)
TOO_DEEP = "macro stopped: it calls itself too deep"
ORDER = '"0123456789' + ascii_lowercase + "-"
REGISTERS = frozenset(ascii_letters + digits + '"-_')
MARKS = frozenset(ascii_lowercase)
UNNAMED = ("", '"')
BLACK_HOLE = "_"
COMPARE_STEPS = (1 << 16, 1 << 10, 1)  # slice sizes `follow` compares two texts with
SHIFTED = "12345678"  # "1-"8 move up one place when a new delete of a line or more arrives ("9 falls off)
SHOWN = 50  # characters of a register (or a mark's line) that :reg and :marks show

# ---------------------------------------------------------------- registers


def kind_of(s: Any) -> str:
    return BLOCK if s.blockwise else LINE if s.linewise else CHAR


def _get(registers: tuple, name: str) -> tuple[str, str] | None:
    return next(((text, kind) for key, text, kind in registers if key == name.lower()), None)


def fetch(s: Any, name: str) -> tuple[str, str] | None:
    """(text, kind) of register `name` ("" and '"' are the unnamed one), None when empty or "_"."""
    if name in UNNAMED:
        return (s.register, kind_of(s)) if s.register else None
    return _get(s.registers, name)


def _joined(old: tuple[str, str], text: str, kind: str) -> tuple[str, str]:
    """An uppercase register appends; a line added to characters (or the other way) makes it linewise."""
    old_text, old_kind = old
    if old_kind == LINE and kind != LINE:
        return old_text + text + "\n", LINE
    if old_kind != LINE and kind == LINE:
        return old_text + "\n" + text, LINE
    return old_text + text, old_kind


def write(registers: tuple, name: str, text: str, kind: str = CHAR) -> tuple:
    """Registers with `text` in `name` (uppercase appends; empty text clears the register)."""
    table = {key: (t, k) for key, t, k in registers}
    low = name.lower()
    if name.isupper() and low in table:
        text, kind = _joined(table[low], text, kind)
    table = {**table, low: (text, kind)}
    rows = ((key, t, k) for key, (t, k) in table.items() if t)
    return tuple(sorted(rows, key=lambda row: ORDER.index(row[0])))


def keep(s: Any, text: str, kind: str, *, yank: bool) -> Any:
    """Store a yank or a delete: in the register typed with '"' (and the unnamed one), else a yank goes to "0, a
    delete of a line or more to "1 (shifting "1-"8) and a smaller one to "-. "_ keeps nothing."""
    name = s.use_register
    if not text or name == BLACK_HOLE:
        return s
    registers = s.registers
    if name in UNNAMED:
        name = "0" if yank else "-" if kind == CHAR and "\n" not in text else "1"
        if name == "1":
            registers = tuple((str(int(k) + 1) if k in SHIFTED else k, t, w) for k, t, w in registers if k != "9")
    registers = write(registers, name, text, kind)
    text, kind = _get(registers, name) or (text, kind)
    return s.set(registers=registers, register=text, linewise=kind == LINE, blockwise=kind == BLOCK)


def _clip(text: str) -> str:
    return text.replace("\n", "^J")[:SHOWN]


def listing(s: Any, names: str = "") -> str:
    """The :reg text, one register per line (only `names` when given)."""
    rows = ((('"', s.register, kind_of(s)),) if s.register else ()) + s.registers
    shown = [f'  {kind[0]}  "{key}   {_clip(text)}' for key, text, kind in rows if not names or key in names]
    return "\n".join(["Type Name Content", *shown]) if shown else "no registers"


def put(before: bool):
    """p / P: the register typed with '"' (else the unnamed one) after or before the cursor, count times."""
    def fn(s: Any, n: int | None, ch: str) -> Any:
        found = fetch(s, s.use_register)
        if found is None:
            return s
        text, kind = found
        t, c, count = s.text, s.cursor, n or 1
        if kind == BLOCK:
            return block_put(s, text, before, count)
        if kind == LINE:
            body = text * count
            start, end = line_bounds(t, c)
            at = start if before else end
            buf = replace_span(s.buffer, at, at, body if before else "\n" + body[:-1])
            return s.set(buffer=buf.set(cursor=first_blank(buf.value, at if before else at + 1)))
        at = c if before or c >= line_bounds(t, c)[1] else c + 1
        buf = replace_span(s.buffer, at, at, text * count)
        return s.set(buffer=buf.set(cursor=max(at, buf.cursor - 1)))
    return fn


# ---------------------------------------------------------------- macros


def record(s: Any, n: int | None, ch: str) -> Any:
    """q{a-z}: record the keys that follow into a register (q{A-Z} appends); q again stops (the state does it)."""
    return s.set(macro_into=ch, macro_keys=()) if ch.lower() in MARKS else s


def replay(s: Any, n: int | None, ch: str) -> Any:
    """@{register} feeds its text as keys, count times (undo, . and counts work as typed); @@ replays the last."""
    name = s.last_macro if ch == "@" else ch
    if name not in REGISTERS or name == BLACK_HOLE:
        return s.set(message="no previous macro" if ch == "@" else "")
    found = fetch(s, name)
    if found is None:
        return s.set(message=f"register {name} is empty")
    if s.macro_depth >= MACRO_DEPTH:
        return s.set(message=TOO_DEEP)
    out = s.set(last_macro=name, macro_depth=s.macro_depth + 1)
    for _ in range(n or 1):
        for k in keys_of(found[0]):
            out = out.handle(Key(k))
            if out.failed or out.message == TOO_DEEP:  # a motion that fails (or one level too deep) stops it all
                return out.set(macro_depth=s.macro_depth)
    return out.set(macro_depth=s.macro_depth)


def key_text(keys: tuple[str, ...]) -> str:
    """Keys as register text: characters stay, named keys become <esc>, <enter>... ("<" is <lt>)."""
    return "".join("<lt>" if k == "<" else k if len(k) == 1 else f"<{k}>" for k in keys)


def pasted_keys(text: str, *, inserting: bool) -> tuple[str, ...]:
    """A paste during a recording is kept as the keys that type it. In insert mode, ctrl+u takes back the indentation
    that enter repeats: the pasted text brings its own."""
    line_break = ("enter", "ctrl+u") if inserting else ("enter",)
    return tuple(key for ch in text for key in (line_break if ch == "\n" else (ch,)))


# ---------------------------------------------------------------- marks


def set_mark(marks: tuple, name: str, pos: tuple[int, int]) -> tuple:
    return tuple(sorted((*(m for m in marks if m[0] != name), (name, *pos))))


def mark_here(s: Any, n: int | None, ch: str) -> Any:
    """m{a-z}: mark the cursor position."""
    if ch not in MARKS:
        return s
    return s.set(marks=set_mark(s.marks, ch, s.position), marks_for=s.content)


def follow(marks: tuple, old: Content, new: Content) -> tuple:
    """Marks after the text went from `old` to `new`: below the changed lines they shift by the lines added or
    removed, on a removed line they go away.
    shortcut: the change is found by comparing whole lines from both ends, so with repeated identical lines the
    wrong copy may be taken as removed; track the edited span instead if that matters. The comparison runs on
    characters (in C) and counts the equal lines, so a big text is not split."""
    a, b = lines_of(old), lines_of(new)
    if a.count == b.count:
        return marks
    shortest = min(a.count, b.count)
    first = min(shortest, _same_first(a, b))
    same = min(shortest - first, _same_last(a, b))
    old_end, new_end = a.count - same, b.count - same
    moved = (_moved(m, first, old_end, new_end) for m in marks)
    return tuple(m for m in moved if m is not None)


def _same_first(a: Lines, b: Lines) -> int:
    """How many lines at the start of both texts are equal."""
    old, new = a.text, b.text
    p = _common(old, new, reverse=False)  # the lines before p are equal; the one at p too if both end there
    return a.line_of(p) + (_ends_line(old, p) and _ends_line(new, p))


def _same_last(a: Lines, b: Lines) -> int:
    """How many lines at the end of both texts are equal."""
    old, new = a.text, b.text
    q = _common(old, new, reverse=True)  # the lines after it are equal; the one it cuts too if both start there
    i, j = len(old) - q, len(new) - q
    return a.count - 1 - a.line_of(i) + (_starts_line(old, i) and _starts_line(new, j))


def _ends_line(t: Content, i: int) -> bool:
    return i == len(t) or t[i] == "\n"


def _starts_line(t: Content, i: int) -> bool:
    return i == 0 or t[i - 1] == "\n"


def _common(a: Content, b: Content, *, reverse: bool) -> int:
    """Length of the common start (or end) of two texts, compared in big slices, then smaller ones (in C)."""
    size, most = 0, min(len(a), len(b))
    for step in COMPARE_STEPS:
        while size + step <= most and _piece(a, size, step, reverse) == _piece(b, size, step, reverse):
            size += step
    return size


def _piece(t: Content, size: int, step: int, reverse: bool) -> str:
    """The `step` characters after the first `size` ones (from the end with `reverse`)."""
    return t[len(t) - size - step : len(t) - size] if reverse else t[size : size + step]


def _moved(mark: tuple, first: int, old_end: int, new_end: int) -> tuple | None:
    name, line, col = mark
    if line >= old_end:
        return name, line + new_end - old_end, col
    if line < new_end:
        return mark
    return (name, new_end - 1, col) if new_end > first else None  # joined into the last changed line, or deleted


def mark_listing(s: Any) -> str:
    lines = s.text.split("\n")
    rows = [f" {name}  {line + 1:>5} {col:>4}  {_clip(lines[line]) if line < len(lines) else ''}"
            for name, line, col in s.marks]
    return "\n".join(["mark  line  col text", *rows]) if rows else "no marks"


# ---------------------------------------------------------------- blocks


def _pos(t: Content, i: int) -> tuple[int, int]:
    return line_no(t, i), i - line_bounds(t, i)[0]


def block_bounds(t: Content, anchor: int, cursor: int, column: int | None) -> tuple[int, int, int, int | None]:
    """The block between the anchor and the cursor's line at its wanted `column` (it stays wide across short lines,
    as in Vim); None ($) takes every line up to its end."""
    (la, ca), (lc, cc) = _pos(t, anchor), _pos(t, cursor)
    if column is None:
        return min(la, lc), max(la, lc), min(ca, cc), None
    return min(la, lc), max(la, lc), min(ca, column), max(ca, column) + 1


def _lines(t: str, first: int, last: int) -> tuple[int, int]:
    """[start, end) of the lines first..last."""
    return nth_line(t, first), line_bounds(t, nth_line(t, last))[1]


def block_operate(s: Any, op: str) -> Any:
    """d, y, c or ~ on the block of `s`; > and < shift its lines."""
    first, last, left, end = s.block()
    t = s.text
    a, b = _lines(t, first, last)
    done = s.set(mode=NORMAL)
    if op in "<>":
        return done.operate(op, a, b, True)
    rows = t[a:b].split("\n")
    pieces = [row[left:len(row) if end is None else end] for row in rows]
    home = a + min(left, len(rows[0]))
    if op == "y":
        return keep(done, "\n".join(pieces), BLOCK, yank=True).set(buffer=done.buffer.set(cursor=home))
    if op == "~":
        out = [row[:left] + swap_case(piece) + row[left + len(piece):] for row, piece in zip(rows, pieces, strict=True)]
    else:
        done = keep(done, "\n".join(pieces), BLOCK, yank=False)
        out = [row[:left] + row[left + len(piece):] for row, piece in zip(rows, pieces, strict=True)]
    done = done.set(buffer=replace_span(done.buffer, a, b, "\n".join(out)).set(cursor=home))
    return done.set(mode=INSERT, block_insert=(first, last, left, False, out[0])) if op == "c" else done


def block_insert(after: bool):
    """I (before the block) and A (after it; past the line ends with $) on every line of the block."""
    def fn(s: Any) -> Any:
        if s.mode != VISUAL_BLOCK:
            return s
        first, last, left, end = s.block()
        t = s.text
        start, stop = _lines(t, first, first)
        row, buf = t[start:stop], s.buffer
        col = end if after else left
        at = len(row) if col is None else col
        if after and len(row) < at:  # A on a short line pads it with spaces, as Vim does
            buf = replace_span(buf, stop, stop, " " * (at - len(row)))
            row = row.ljust(at)
        cursor = start + min(at, len(row))
        return s.set(mode=INSERT, buffer=buf.set(cursor=cursor, typing=False),
                     block_insert=(first, last, col, after, row))
    return fn


def _typed_into(row: str, typed: str, col: int | None, pad: bool) -> str:
    at = len(row) if col is None else col
    if not pad and len(row) <= at:
        return row  # I and c leave the lines that do not reach the block alone
    row = row.ljust(at)
    return row[:at] + typed + row[at:]


def block_finish(s: Any) -> Any:
    """Leaving insert after I, A or c on a block: the text typed on its first line goes on the others too
    (nothing is copied when the typing broke the line or deleted text)."""
    first, last, col, pad, before = s.block_insert
    done = s.set(block_insert=None)
    t = s.text
    start, stop = _lines(t, first, first)
    now = t[start:stop]
    at, size = len(before) if col is None else min(col, len(before)), len(now) - len(before)
    if size <= 0 or last <= first or now[:at] + now[at + size:] != before:
        return done
    a, b = stop + 1, _lines(t, last, last)[1]
    rows = [_typed_into(row, now[at:at + size], col, pad) for row in t[a:b].split("\n")]
    return done.set(buffer=replace_span(done.buffer, a, b, "\n".join(rows)).set(cursor=start + at))


def _put_piece(row: str, piece: str, at: int, width: int) -> str:
    row = row.ljust(at)
    tail = row[at:]
    return row[:at] + (piece.ljust(width) if tail else piece) + tail


def block_put(s: Any, text: str, before: bool, times: int) -> Any:
    """p / P of a block: each line of it goes into the next line at the cursor column (new lines at the end)."""
    t = s.text
    line, col = _pos(t, s.cursor)
    start, stop = _lines(t, line, line)
    at = col if before or start == stop else col + 1
    pieces = [piece * times for piece in text.split("\n")]
    total = lines_of(t).count
    last = min(total, line + len(pieces)) - 1
    b = _lines(t, last, last)[1]
    rows = [*t[start:b].split("\n"), *[""] * max(0, line + len(pieces) - total)]
    width = max(map(len, pieces))
    out = [_put_piece(row, piece, at, width) for row, piece in zip(rows, pieces, strict=True)]
    return s.set(buffer=replace_span(s.buffer, start, b, "\n".join(out)).set(cursor=start + at))
