"""Modal text editing with a Vim-like keymap: `ModalEditorState` (text, mode, registers, history) and `ModalEditor`.

    class Notes(Model):
        editor: ModalEditorState = ModalEditorState(id="editor").load(source)

    @update.on((Key, Paste, Click))                # before the bind: ex commands the app must act on
    def ex(m, msg):
        cmd = m.editor.command(msg)                # EditorCommand("w", "notes.txt") for ":w notes.txt"
        if cmd is None:
            return None
        ...                                        # save, quit, open: the state does no IO

    update.bind("editor")
    ModalEditor(m.editor, language="python", relative=True)

    feed(state, "2dwP")                            # keys from a string: <esc>, <enter>, <c-r>, <up>...

The keymap is Vim-like (not Helix): modes normal, insert, visual, visual-line and command (":" "/" "?").
Normal mode takes counts, operators (d c y > <) with motions or text objects, and the usual edits; the
tables (`MOTIONS`, `ACTIONS`, `TEXT_OBJECTS`, `ALIASES`) are plain dicts and `state.map(keys, fn)` adds a
normal-mode mapping of one app. Ex commands handled here: `:<n>`, `:s/old/new/[g]`, `:%s/old/new/[g]`, `:noh`;
any other (`:w`, `:q`, `:wq`, `:x`, `:e path`...) comes back from `command(msg)` for the app to act on.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any

from ..core.keys import Click, Key, Paste, Scroll
from ..core.state import TAB, Field, Model, _line_bounds, clamp
from ..layout.stack import row
from ..render.buffer import Buffer
from ..render.node import Node, Rect, Text
from ..render.style import Style, StyleLike
from ..render.text import char_width, str_width
from .forms import Input, TextArea, _scroll
from .modal_motions import (
    EXCLUSIVE,
    INCLUSIVE,
    LINEWISE,
    MOTIONS,
    TEXT_OBJECTS,
    clamp_normal,
    first_blank,
    goto_line,
    key_seq,
    line_no,
    nth_line,
    repeated,
    replace_span,
    search_text,
    swap_case,
    vertical,
    word_end,
    word_forward,
    word_object,
)

NORMAL, INSERT, VISUAL, VISUAL_LINE, COMMAND = "normal", "insert", "visual", "visual-line", "command"
MODE_COLORS = {NORMAL: "$primary", INSERT: "$success", VISUAL: "$warning", VISUAL_LINE: "$warning",
               COMMAND: "$secondary"}
OPERATORS = frozenset("dcy><")
ESCAPES = ("esc", "ctrl+[")
TOKENS = {"esc": "esc", "enter": "enter", "cr": "enter", "bs": "backspace", "tab": "tab", "space": " ", "lt": "<",
          "del": "delete"}
END_COLUMN = 1 << 30  # "$" keeps the cursor at the end of every line it moves to
DEFAULT_ROWS = 20  # visible rows assumed for scrolling and ctrl+d/ctrl+u until the app sets `rows`
WHEEL = 3  # lines per wheel step
MATCH = Style(fg="$bg", bg="$warning")
_EX = re.compile(r"([A-Za-z]+)(!?)\s*(.*)")
_SUBSTITUTE = re.compile(r"(%?)s/((?:\\/|[^/])*)/((?:\\/|[^/])*)/?(g?)")
_TOKEN = re.compile(r"<([^<>\s]+)>|(.)", re.DOTALL)
INCOMPLETE = object()  # the keys so far start a command: wait for more

Run = Callable[["ModalEditorState"], "ModalEditorState"]


@dataclass(frozen=True)
class EditorCommand:
    """An ex command for the app: `:w notes.txt` is EditorCommand("w", "notes.txt"), `:q!` has `bang`.
    `:x` arrives as "wq"."""

    name: str
    args: str = ""
    bang: bool = False


@dataclass(frozen=True)
class Action:
    """A normal-mode command: `fn(state, count or None, char)` returns the new state; `change` makes `.` repeat it."""

    fn: Callable[[Any, int | None, str], Any]
    change: bool = False
    takes_char: bool = False


@dataclass(frozen=True)
class _Parsed:
    run: Run
    change: bool = False
    column: str = "set"


# ---------------------------------------------------------------- text helpers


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


def feed(state: ModalEditorState, keys: str) -> ModalEditorState:
    """Apply the keys of `keys_of(keys)` one by one (tests, docs and mappings)."""
    for k in keys_of(keys):
        state = state.handle(Key(k))
    return state


ALIASES = {"x": "dl", "X": "dh", "D": "d$", "C": "c$", "s": "cl", "S": "cc", "Y": "yy"}


# ---------------------------------------------------------------- the state


class ModalEditorState(Model):
    """Text, mode and history of a modal editor. Use with `update.bind(name)`; `id` makes clicks and the wheel work.

        ModalEditorState(id="editor").load("print('hi')")
        state.command(msg)            # EditorCommand for ":w", ":q"... (None otherwise): check before the bind
        state.map(" f", fn)           # normal-mode mapping: fn(state) -> state
    """

    buffer: Field = Field("", cursor=0, multiline=True)
    id: Hashable | None = None
    mode: str = NORMAL
    pending: tuple[str, ...] = ()  # keys of an unfinished normal-mode command ("2d", "g", "di")
    register: str = ""  # the unnamed register (yank, delete, change)
    linewise: bool = False  # the register holds whole lines
    anchor: int = 0  # the other end of the visual selection
    prompt: Field = Field()  # the command line in command mode
    prompt_kind: str = ":"  # ":" ex command, "/" search forward, "?" search backwards
    search: str = ""
    search_back: bool = False
    highlight: bool = False  # search matches are marked (until :noh)
    last_find: tuple[str, str] | None = None  # (f/t/F/T, char) for ; and ,
    last_change: tuple = ()  # keys (and Paste) of the last change, for "."
    recording: tuple = ()  # keys of the change being typed in insert mode
    change_depth: int = 0  # undo depth when the change started (its steps become one)
    column: int = 0  # wanted column for j/k
    message: str = ""
    dirty: bool = False
    top: int = 0  # first visible line
    rows: int = DEFAULT_ROWS  # visible lines (the app may set it on Resize)
    keymap: tuple[tuple[tuple[str, ...], Run], ...] = ()
    request: EditorCommand | None = None  # the ex command the last message issued

    def __post_init__(self) -> None:
        if not self.buffer.multiline:
            object.__setattr__(self, "buffer", self.buffer.set(multiline=True))

    # ------------------------------------------------------------ reading

    @property
    def text(self) -> str:
        return self.buffer.value

    @property
    def cursor(self) -> int:
        return self.buffer.cursor

    @property
    def position(self) -> tuple[int, int]:
        """(line, column) of the cursor, 0-based."""
        t, c = self.text, self.cursor
        return line_no(t, c), c - _line_bounds(t, c)[0]

    def visual_span(self) -> tuple[int, int] | None:
        """The selected [start, end) in visual modes (visual-line: whole lines), else None."""
        t, c = self.text, self.cursor
        a, b = min(self.anchor, c), max(self.anchor, c)
        if self.mode == VISUAL:
            return a, min(len(t), b + 1)
        if self.mode == VISUAL_LINE:
            return _line_bounds(t, a)[0], _line_bounds(t, b)[1]
        return None

    def command(self, msg: Any) -> EditorCommand | None:
        """The ex command `msg` would issue (":w" then enter), or None. Then let the bind (or `handle`) apply it."""
        return self.handle(msg).request

    # ------------------------------------------------------------ building

    def load(self, text: str) -> ModalEditorState:
        """A fresh buffer with `text` (no history, not dirty, normal mode)."""
        return self.set(buffer=Field(text, cursor=0, multiline=True), mode=NORMAL, pending=(), top=0, column=0,
                        dirty=False, anchor=0, recording=(), message="", request=None)

    def map(self, keys: str, action: Run) -> ModalEditorState:
        """Add a normal-mode mapping: `keys` (as in `feed`) run `action(state)`. Mappings win over built-in keys."""
        seq = keys_of(keys)
        return self.set(keymap=(*(m for m in self.keymap if m[0] != seq), (seq, action)))

    # ------------------------------------------------------------ messages

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Paste):
            return True
        if isinstance(msg, (Click, Scroll)):
            return self._ours(msg.target)
        name = getattr(msg, "name", None) if isinstance(msg, Key) else None
        if name is None:
            return False
        if self.mode == COMMAND or self.pending:
            return True
        if self.mode == INSERT:
            return name in ESCAPES or self.buffer.handles(msg)
        return name in _first_keys() or name.isdigit() or any(m[0][0] == name for m in self.keymap)

    def handle(self, msg: Any) -> ModalEditorState:
        s = self.set(request=None)
        before = self.text
        if isinstance(msg, Paste):
            s = s._paste(msg)
        elif isinstance(msg, Click) and self._ours(msg.target):
            s = s._click(msg)
        elif isinstance(msg, Scroll) and self._ours(msg.target):
            step = msg.delta * WHEEL
            s = s.set(buffer=s.buffer.set(cursor=vertical(s, s.cursor, step)), top=s.top + step)
        elif isinstance(msg, Key) and isinstance(getattr(msg, "name", None), str):
            s = s._key(msg.name)
        else:
            return self
        return s._settle(dirty=s.dirty or s.text != before)

    # ------------------------------------------------------------ dispatch

    def _ours(self, target: Any) -> bool:
        return self.id is not None and isinstance(target, tuple) and len(target) == 3 and target[0] == self.id

    def _key(self, name: str) -> ModalEditorState:
        if self.mode == INSERT:
            return self._insert_key(name)
        if self.mode == COMMAND:
            return self._command_key(name)
        return self._normal_key(name.replace("ctrl+[", "esc"))

    def _settle(self, *, dirty: bool) -> ModalEditorState:
        """Keep the cursor on a character (outside insert mode) and visible."""
        buf = self.buffer
        if self.mode != INSERT:
            buf = buf.set(cursor=clamp_normal(buf.value, buf.cursor), anchor=None)
        line = line_no(buf.value, buf.cursor)
        top = max(0, clamp(self.top, line - max(1, self.rows) + 1, line))
        return self.set(buffer=buf, top=top, dirty=dirty)

    def _collapse(self, depth: int) -> ModalEditorState:
        """The undo steps pushed since `depth` become one (a change undoes at once).
        shortcut: at the history limit (200 steps) the old steps shift and the change stays split; fine for edits."""
        stack = self.buffer.undo_stack
        return self.set(buffer=self.buffer.set(undo_stack=stack[: depth + 1])) if len(stack) > depth + 1 else self

    def _normal_key(self, name: str) -> ModalEditorState:
        keys = (*self.pending, name)
        if name == "esc":
            return self.set(pending=(), mode=NORMAL)
        parsed = self._parse(keys)
        if parsed is INCOMPLETE:
            return self.set(pending=keys)
        s = self.set(pending=(), message="")
        if not isinstance(parsed, _Parsed):
            return s
        depth = len(s.buffer.undo_stack)
        out = parsed.run(s)
        if parsed.column != "keep":
            out = out.set(column=END_COLUMN if parsed.column == "end" else out.position[1])
        if out.mode == INSERT and s.mode != INSERT:  # the whole insert session will undo as one step
            return out.set(recording=keys if parsed.change else (), change_depth=depth)
        return out.set(last_change=keys)._collapse(depth) if parsed.change else out

    def _parse(self, keys: tuple[str, ...]) -> Any:
        """What the keys typed so far mean: a `_Parsed`, INCOMPLETE or None (unknown)."""
        count, i = _count(keys)
        rest = keys[i:]
        if not rest:
            return INCOMPLETE
        if self.mode != NORMAL:
            return self._parse_visual(count, rest)
        mapped = self._mapped(rest)
        if mapped is not None:
            return mapped
        if len(rest) == 1 and rest[0] in ALIASES:
            return self._parse(keys[:i] + key_seq(ALIASES[rest[0]]))
        if rest[0] in OPERATORS:
            return _operator(rest[0], count, rest[1:])
        found = _lookup(ACTIONS, rest)
        if found is INCOMPLETE:
            return INCOMPLETE
        if found is not None:
            action, ch = found
            return _Parsed(lambda s: action.fn(s, count, ch), action.change)
        return _motion(rest, count, lambda s, a, b, kind: s._move(b))

    def _mapped(self, rest: tuple[str, ...]) -> Any:
        for seq, action in self.keymap:
            if seq == rest:
                return _Parsed(action)
        return INCOMPLETE if any(seq[: len(rest)] == rest for seq, _ in self.keymap) else None

    def _parse_visual(self, count: int | None, rest: tuple[str, ...]) -> Any:
        key = rest[0]
        if len(rest) == 1 and key in VISUAL_ACTIONS:
            return _Parsed(VISUAL_ACTIONS[key])
        return _motion(rest, count, lambda s, a, b, kind: s._move(b))

    def _move(self, target: int) -> ModalEditorState:
        return self.set(buffer=self.buffer.set(cursor=target, anchor=None, typing=False))

    # ------------------------------------------------------------ insert and command modes

    def _insert_key(self, name: str) -> ModalEditorState:
        if name in ESCAPES:
            return self._leave_insert()
        key = Key(name)
        if not self.buffer.handles(key):
            return self
        return self.set(buffer=self.buffer.handle(key), recording=(*self.recording, name) if self.recording else ())

    def _leave_insert(self) -> ModalEditorState:
        t, c = self.text, self.cursor
        back = c - 1 if c > _line_bounds(t, c)[0] else c
        done = self.set(mode=NORMAL, buffer=self.buffer.set(cursor=back, typing=False), recording=())
        done = done.set(column=done.position[1])
        if self.recording:
            done = done.set(last_change=(*self.recording, "esc"))
        return done._collapse(self.change_depth)

    def _paste(self, msg: Paste) -> ModalEditorState:
        if self.mode == COMMAND:
            return self.set(prompt=self.prompt.paste(msg.text))
        depth = len(self.buffer.undo_stack)
        span = self.visual_span()
        buf = self.buffer.set(anchor=span[0], cursor=span[1]) if span else self.buffer
        out = self.set(buffer=buf.paste(msg.text), mode=INSERT if self.mode == INSERT else NORMAL)
        if self.mode == INSERT:
            return out.set(recording=(*self.recording, msg) if self.recording else ())
        return out._collapse(depth)

    def _click(self, msg: Click) -> ModalEditorState:
        _, line, x0 = msg.target
        t = self.text
        start = nth_line(t, line)
        end = _line_bounds(t, start)[1]
        i, used = start, 0
        while i < end and used + char_width(t[i]) <= msg.x - x0:
            used += char_width(t[i])
            i += 1
        mode = NORMAL if self.mode == COMMAND else self.mode
        moved = self.set(mode=mode, pending=(), buffer=self.buffer.set(cursor=i, anchor=None, typing=False))
        return moved.set(column=i - start)

    def _command_key(self, name: str) -> ModalEditorState:
        if name in ESCAPES or (name == "backspace" and not self.prompt.value):
            return self.set(mode=NORMAL, prompt=Field())
        if name == "enter":
            line, kind = self.prompt.value, self.prompt_kind
            done = self.set(mode=NORMAL, prompt=Field())
            return done._ex(line) if kind == ":" else done._find(line, back=kind == "?")
        key = Key(name)
        return self.set(prompt=self.prompt.handle(key)) if self.prompt.handles(key) else self

    def _find(self, text: str, *, back: bool) -> ModalEditorState:
        text = text or self.search
        s = self.set(search=text, search_back=back, highlight=bool(text))
        found = search_text(s.text, s.cursor, text, back)
        if found is None:
            return s.set(message=f"pattern not found: {text}" if text else "no previous search")
        moved = s._move(found)
        return moved.set(column=moved.position[1])

    def _ex(self, line: str) -> ModalEditorState:
        line = line.strip()
        if not line:
            return self
        if line.isdigit():
            return self._move(goto_line(self, self.cursor, int(line), ""))
        sub = _SUBSTITUTE.fullmatch(line)
        if sub:
            whole, old, new, every = sub.groups()
            return self._substitute(old.replace("\\/", "/"), new.replace("\\/", "/"), bool(whole), bool(every))
        found = _EX.fullmatch(line)
        if found is None:
            return self.set(message=f"not an editor command: {line}")
        name, bang, args = found.groups()
        if name in ("noh", "nohlsearch"):
            return self.set(highlight=False)
        return self.set(request=EditorCommand("wq" if name == "x" else name, args.strip(), bool(bang)))

    def _substitute(self, old: str, new: str, whole: bool, every: bool) -> ModalEditorState:
        if not old:
            return self.set(message="empty pattern")
        lines = self.text.split("\n")
        here = self.position[0]
        chosen = range(len(lines)) if whole else range(here, here + 1)
        hits = [(lines[i].count(old) if every else min(1, lines[i].count(old))) if i in chosen else 0
                for i in range(len(lines))]
        total = sum(hits)
        if not total:
            return self.set(message=f"pattern not found: {old}")
        out = [line.replace(old, new, -1 if every else 1) if hits[i] else line for i, line in enumerate(lines)]
        text = "\n".join(out)
        last = max(i for i, h in enumerate(hits) if h)
        buf = self.buffer.set_text(text, cursor=first_blank(text, nth_line(text, last)))
        return self.set(buffer=buf, message=f"{total} substitution{'s' if total > 1 else ''}")

    # ------------------------------------------------------------ edits used by the tables

    def operate(self, op: str, a: int, b: int, linewise: bool) -> ModalEditorState:
        """Apply operator d, c, y, >, < or ~ to [a, b) (linewise: the whole lines from a to b)."""
        t = self.text
        if linewise or op in "<>":
            a, b = _line_bounds(t, a)[0], _line_bounds(t, max(a, b - 1) if not linewise else b)[1]
        text = t[a:b] + ("\n" if linewise else "")
        if op in "<>":
            return self._indent(a, b, op == ">")
        if op == "~":
            return self.set(buffer=replace_span(self.buffer, a, b, swap_case(t[a:b])).set(cursor=a))
        s = self.set(register=text, linewise=linewise) if text else self
        if op == "y":
            same = line_no(t, a) == line_no(t, self.cursor)
            return s._move(self.cursor if linewise and same else a).set(mode=NORMAL)
        if op == "c":
            return s.set(buffer=replace_span(s.buffer, a, b, ""), mode=INSERT)
        return s._delete(a, b, linewise)

    def _delete(self, a: int, b: int, linewise: bool) -> ModalEditorState:
        t = self.text
        if linewise:
            a, b = (a, b + 1) if b < len(t) else (max(0, a - 1), b)
        buf = replace_span(self.buffer, a, b, "")
        if linewise:
            buf = buf.set(cursor=first_blank(buf.value, min(a, len(buf.value))))
        return self.set(buffer=buf, mode=NORMAL)

    def _indent(self, a: int, b: int, right: bool) -> ModalEditorState:
        t = self.text
        lines = t[a:b].split("\n")
        if right:
            out = [TAB + line if line else line for line in lines]
        else:
            out = [line[len(line) - len(line.lstrip(" "))
                        if len(line) - len(line.lstrip(" ")) < len(TAB) else len(TAB):] for line in lines]
        buf = replace_span(self.buffer, a, b, "\n".join(out))
        return self.set(buffer=buf.set(cursor=first_blank(buf.value, a)), mode=NORMAL)


# ---------------------------------------------------------------- parsing helpers


def _count(keys: tuple[str, ...]) -> tuple[int | None, int]:
    """The count at the start of `keys` and where it ends ("0" alone is a motion)."""
    i = 0
    while i < len(keys) and keys[i].isdigit() and len(keys[i]) == 1 and (i or keys[i] != "0"):
        i += 1
    return (int("".join(keys[:i])) if i else None), i


def _lookup(table: dict, keys: tuple[str, ...]) -> Any:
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


def _times(a: int | None, b: int | None) -> int | None:
    return None if a is None and b is None else (a or 1) * (b or 1)


def _motion(keys: tuple[str, ...], count: int | None, apply: Callable[..., ModalEditorState]) -> Any:
    """Parse a motion; `apply(state, start, target, kind)` runs once it is complete."""
    found = _lookup(MOTIONS, keys)
    if found is None or found is INCOMPLETE:
        return found
    motion, ch = found

    def run(s: ModalEditorState) -> ModalEditorState:
        target = motion.fn(s, s.cursor, count, ch)
        if motion.takes_char:
            s = s.set(last_find=(keys[0], ch))
        return s if target is None else apply(s, s.cursor, target, motion.kind)
    return _Parsed(run, column=motion.column)


def _operator(op: str, count: int | None, tail: tuple[str, ...]) -> Any:
    more, j = _count(tail)
    rest, n = tail[j:], _times(count, more)
    if not rest:
        return INCOMPLETE
    change = op != "y"
    if rest == (op,):
        return _Parsed(lambda s: _lines(s, op, n or 1), change)
    if rest[0] in "ia":
        if len(rest) == 1:
            return INCOMPLETE
        obj = TEXT_OBJECTS.get(rest[1]) if len(rest) == 2 else None
        return None if obj is None else _Parsed(lambda s: _object(s, op, obj, rest[0] == "i"), change)
    if op == "c" and rest == ("w",):
        return _Parsed(lambda s: _change_word(s, n), True)
    parsed = _motion(rest, n, lambda s, a, b, kind: _ranged(s, op, a, b, kind))
    return _Parsed(parsed.run, change) if isinstance(parsed, _Parsed) else parsed


def _change_word(s: ModalEditorState, n: int | None) -> ModalEditorState:
    """"cw" on a word changes to its end (like "ce" but stopping on the current word), as in Vim."""
    t, c = s.text, s.cursor
    if c >= len(t) or t[c].isspace():
        return s.operate("c", c, repeated(word_forward)(s, c, n, ""), False)
    end = word_end(t, c - 1)
    for _ in range((n or 1) - 1):
        end = word_end(t, end)
    return s.operate("c", c, min(len(t), end + 1), False)


def _lines(s: ModalEditorState, op: str, n: int) -> ModalEditorState:
    t, c = s.text, s.cursor
    last = nth_line(t, min(line_no(t, c) + n - 1, t.count("\n")))
    if op == "c":
        a, b = _line_bounds(t, c)[0], _line_bounds(t, last)[1]
        return s.set(register=t[a:b] + "\n", linewise=True, buffer=replace_span(s.buffer, a, b, ""), mode=INSERT)
    return s.operate(op, c, last, True)


def _object(s: ModalEditorState, op: str, obj, inner: bool) -> ModalEditorState:
    span = obj(s.text, s.cursor, inner)
    if span is None or (span[0] == span[1] and op != "c"):
        return s
    return s.operate(op, span[0], span[1], False)


def _ranged(s: ModalEditorState, op: str, a: int, b: int, kind: str) -> ModalEditorState:
    t = s.text
    a, b = min(a, b), max(a, b)
    if kind == LINEWISE:
        return s.operate(op, a, b, True)
    if kind == INCLUSIVE and b < len(t) and t[b] != "\n":
        b += 1
    elif kind == EXCLUSIVE and b > a and line_no(t, a) != line_no(t, b) and b == _line_bounds(t, b)[0]:
        b -= 1  # "dw" on the last word of a line stops at the line break
    return s.operate(op, a, b, False)


# ---------------------------------------------------------------- actions


def _insert_at(where: Callable[[str, int], int]):
    def fn(s: ModalEditorState, n, ch) -> ModalEditorState:
        return s.set(mode=INSERT, buffer=s.buffer.set(cursor=where(s.text, s.cursor), typing=False))
    return fn


def _after(t: str, c: int) -> int:
    return min(c + 1, _line_bounds(t, c)[1])


def _open_line(below: bool):
    def fn(s: ModalEditorState, n, ch) -> ModalEditorState:
        start, end = _line_bounds(s.text, s.cursor)
        at = end if below else start
        buf = replace_span(s.buffer, at, at, "\n")
        buf = buf if below else buf.set(cursor=start)
        return s.set(mode=INSERT, buffer=buf)
    return fn


def _put(before: bool):
    def fn(s: ModalEditorState, n, ch) -> ModalEditorState:
        if not s.register:
            return s
        t, c, times = s.text, s.cursor, n or 1
        if s.linewise:
            body = s.register * times
            start, end = _line_bounds(t, c)
            at = start if before else end
            text = body if before else "\n" + body[:-1]
            buf = replace_span(s.buffer, at, at, text)
            return s.set(buffer=buf.set(cursor=first_blank(buf.value, at if before else at + 1)))
        at = c if before or c >= _line_bounds(t, c)[1] else c + 1
        buf = replace_span(s.buffer, at, at, s.register * times)
        return s.set(buffer=buf.set(cursor=max(at, buf.cursor - 1)))
    return fn


def _replace_char(s: ModalEditorState, n, ch) -> ModalEditorState:
    t, c, times = s.text, s.cursor, n or 1
    if c + times > _line_bounds(t, c)[1]:
        return s
    return s.set(buffer=replace_span(s.buffer, c, c + times, ch * times).set(cursor=c + times - 1))


def _toggle_case(s: ModalEditorState, n, ch) -> ModalEditorState:
    t, c = s.text, s.cursor
    end = min(c + (n or 1), _line_bounds(t, c)[1])
    if end <= c:
        return s
    return s.set(buffer=replace_span(s.buffer, c, end, swap_case(t[c:end])).set(cursor=end))


def _join(s: ModalEditorState, n, ch) -> ModalEditorState:
    buf = s.buffer
    for _ in range(max(1, (n or 2) - 1)):
        t = buf.value
        end = _line_bounds(t, buf.cursor)[1]
        if end >= len(t):
            break
        j = end + 1
        while j < len(t) and t[j] in " \t":
            j += 1
        glue = "" if j >= len(t) or t[j] in "\n)" or (end and t[end - 1] == " ") else " "
        buf = replace_span(buf, end, j, glue).set(cursor=end)
    return s.set(buffer=buf)


def _undo(s: ModalEditorState, n, ch) -> ModalEditorState:
    buf = s.buffer
    for _ in range(n or 1):
        buf = buf.undo()
    return s.set(buffer=buf, message="already at oldest change" if buf is s.buffer else "")


def _redo(s: ModalEditorState, n, ch) -> ModalEditorState:
    buf = s.buffer
    for _ in range(n or 1):
        buf = buf.redo()
    return s.set(buffer=buf)


def _dot(s: ModalEditorState, n, ch) -> ModalEditorState:
    keys = s.last_change
    if not keys:
        return s
    if n:
        _, i = _count(keys)
        keys = (*str(n), *keys[i:])
    for k in keys:
        s = s.handle(k if isinstance(k, Paste) else Key(k))
    return s


def _star(s: ModalEditorState, n, ch) -> ModalEditorState:
    span = word_object(s.text, s.cursor, True)
    if span is None or not s.text[span[0]:span[1]].strip():
        return s.set(message="no word under the cursor")
    return s.set(search=s.text[span[0]:span[1]], search_back=False)._find("", back=False)


def _prompt(kind: str):
    def fn(s: ModalEditorState, n, ch) -> ModalEditorState:
        return s.set(mode=COMMAND, prompt_kind=kind, prompt=Field())
    return fn


def _visual(mode: str):
    def fn(s: ModalEditorState, n=None, ch="") -> ModalEditorState:
        if s.mode == mode:
            return s.set(mode=NORMAL)
        return s.set(mode=mode, anchor=s.anchor if s.mode in (VISUAL, VISUAL_LINE) else s.cursor)
    return fn


ACTIONS: dict[tuple[str, ...], Action] = {key_seq(k): a for k, a in {
    "i": Action(_insert_at(lambda t, c: c), True), "a": Action(_insert_at(_after), True),
    "I": Action(_insert_at(first_blank), True), "A": Action(_insert_at(lambda t, c: _line_bounds(t, c)[1]), True),
    "o": Action(_open_line(True), True), "O": Action(_open_line(False), True),
    "p": Action(_put(False), True), "P": Action(_put(True), True),
    "r": Action(_replace_char, True, True), "~": Action(_toggle_case, True), "J": Action(_join, True),
    "u": Action(_undo), "ctrl+r": Action(_redo), ".": Action(_dot),
    "*": Action(_star), ":": Action(_prompt(":")), "/": Action(_prompt("/")), "?": Action(_prompt("?")),
    "v": Action(_visual(VISUAL)), "V": Action(_visual(VISUAL_LINE)),
}.items()}


def _visual_op(op: str):
    def fn(s: ModalEditorState) -> ModalEditorState:
        span = s.visual_span()
        if span is None:
            return s
        line = s.mode == VISUAL_LINE
        done = s.set(mode=NORMAL).operate(op, span[0], span[1], line)
        return done._move(min(s.anchor, s.cursor)) if op == "y" else done
    return fn


def _swap(s: ModalEditorState) -> ModalEditorState:
    return s.set(anchor=s.cursor)._move(s.anchor)


VISUAL_ACTIONS: dict[str, Run] = {
    "d": _visual_op("d"), "x": _visual_op("d"), "delete": _visual_op("d"), "y": _visual_op("y"),
    "c": _visual_op("c"), ">": _visual_op(">"), "<": _visual_op("<"), "~": _visual_op("~"),
    "o": _swap, "v": _visual(VISUAL), "V": _visual(VISUAL_LINE), ":": lambda s: _prompt(":")(s, None, ""),
}


def _first_keys() -> frozenset[str]:
    """Keys that start a built-in normal or visual command (for `handles`)."""
    tables = (*MOTIONS, *ACTIONS, *map(key_seq, ALIASES), *map(key_seq, VISUAL_ACTIONS))
    return frozenset(seq[0] for seq in tables) | OPERATORS | {"esc", "ctrl+["}


# ---------------------------------------------------------------- the widget


class ModalEditor(Node):
    """Draws an `ModalEditorState`: line numbers, the text (a `TextArea`), search matches and a status line with the
    mode, pending keys, `line:col` and the command prompt or the last message.

        ModalEditor(m.editor, language="python", relative=True)

    Each text row is a click target `(id, line, x of column 0)`; the state turns a click into a cursor move.
    The cursor is a block in every mode (a terminal cell cannot draw a bar); the colored mode tells them apart.
    """

    __slots__ = ("focused", "language", "line_numbers", "relative", "state", "status")
    own_targets = True

    def __init__(self, state: ModalEditorState, *, language: str | None = None, line_numbers: bool = True,
                 relative: bool = False, status: bool = True, focused: bool = True,
                 style: StyleLike = None, **layout) -> None:
        layout.setdefault("id", state.id)
        super().__init__(style, **layout)
        self.state, self.language, self.line_numbers = state, language, line_numbers
        self.relative, self.status, self.focused = relative, status, focused

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, self.state.text.count("\n") + 1 + (1 if self.status else 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        bar = 1 if self.status and rect.h > 1 else 0
        self._body(buf, Rect(rect.x, rect.y, rect.w, rect.h - bar))
        if bar:
            self._status_line().render(buf, Rect(rect.x, rect.y + rect.h - 1, rect.w, 1))

    def _body(self, buf: Buffer, rect: Rect) -> None:
        s = self.state
        lines = s.text.split("\n")
        here, col = s.position
        top = max(0, clamp(s.top, here - rect.h + 1, here))
        shown = lines[top : top + rect.h]
        gutter = len(str(len(lines))) + 1 if self.line_numbers else 0
        if gutter:
            self._numbers(buf, rect, top, len(shown), gutter)
        offset = nth_line(s.text, top)
        chunk = "\n".join(shown)
        span = s.visual_span()
        sel = (max(0, span[0] - offset), min(len(chunk), span[1] - offset)) if span else None
        area = Rect(rect.x + gutter, rect.y, max(0, rect.w - gutter), rect.h)
        TextArea(chunk, s.cursor - offset, focused=self.focused and s.mode != COMMAND, language=self.language,
                 selection=sel if sel and sel[0] < sel[1] else None, style=self.style).render(buf, area)
        if area.w <= 0:
            return
        line = lines[here]
        x0 = area.x - str_width(line[: _scroll(line, col, area.w)])
        if s.highlight and s.search:
            self._matches(buf, area, shown, top, x0)
        if self.id is not None:
            for r in range(len(shown)):
                buf.regions.append(((self.id, top + r, x0), Rect(rect.x, rect.y + r, rect.w, 1)))

    def _numbers(self, buf: Buffer, rect: Rect, top: int, count: int, gutter: int) -> None:
        here = self.state.position[0]
        muted = (self.style | Style(fg="$muted")).cell
        bright = (self.style | Style(fg="$fg", bold=True)).cell
        for r in range(count):
            i = top + r
            label = str(abs(i - here)) if self.relative and i != here else str(i + 1)
            buf.put(rect.x, rect.y + r, label.rjust(gutter - 1), bright if i == here else muted, rect)

    def _matches(self, buf: Buffer, area: Rect, shown: list[str], top: int, x0: int) -> None:
        s, cell = self.state, (self.style | MATCH).cell
        offset = nth_line(s.text, top)
        for r, line in enumerate(shown):
            start = line.find(s.search)
            while start >= 0:
                at = offset + start
                if not at <= s.cursor < at + len(s.search):  # the cursor cell keeps its inverted look
                    buf.put(x0 + str_width(line[:start]), area.y + r, s.search, cell, area)
                start = line.find(s.search, start + len(s.search))
            offset += len(line) + 1

    def _status_line(self) -> Node:
        s = self.state
        badge = Text(f" {s.mode.upper()} ", style=Style(fg="$bg", bg=MODE_COLORS.get(s.mode, "$primary"), bold=True))
        if s.mode == COMMAND:
            middle: Node = Input(s.prompt, prefix=s.prompt_kind, focused=self.focused, grow=1)
        else:
            middle = Text(f" {s.message}", wrap=False, grow=1)
        line, col = s.position
        pending = "".join(k if len(k) == 1 else f"<{k}>" for k in s.pending)
        right = Text(f" {pending}  {'[+] ' if s.dirty else ''}{line + 1}:{col + 1} ", style="$muted", wrap=False)
        return row(badge, middle, right, style=self.style)
