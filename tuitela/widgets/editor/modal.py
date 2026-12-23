"""Modal text editing with a Vim-like keymap: `ModalEditorState` (text, mode, registers, history); the
`ModalEditor` widget that draws it is in `view.py`.

    class Notes(Model):
        editor: ModalEditorState = ModalEditorState().load(source)

    def run(m, cmd):                               # EditorCommand("w", "notes.txt") for ":w notes.txt"
        ...                                        # save, quit, open: the state does no IO

    ModalEditor(m.editor, on_command=run, language="python", relative=True)

    feed(state, "2dwP")                            # keys from a string: <esc>, <enter>, <c-r>, <up>...

The keymap is Vim-like (not Helix): modes normal, insert, visual, visual-line, visual-block (ctrl+v) and command
(":" "/" "?"). Normal mode takes counts, a register ('"a'), operators (d c y > < g~) with motions or text objects,
and the usual edits; the tables (`MOTIONS`, `ACTIONS`, `TEXT_OBJECTS`, `ALIASES`, `VISUAL_ACTIONS`) are plain dicts
and `state.map(keys, fn)` adds a normal-mode mapping of one app. Registers ("a-"z, "A-"Z append, "0 last yank, "1-"9
deletes of a line or more, "- small deletes, "_ black hole), marks (m, ', `, '' after a jump), macros (q, @, @@)
and blocks live in the state too (`registers`). Ex commands handled here: `:<n>`, `:s/old/new/[g]`,
`:%s/old/new/[g]`, `:noh`, `:reg [names]`, `:marks`; any other (`:w`, `:q`, `:wq`, `:x`, `:e path`...) goes to
`on_command(model, EditorCommand)` for the app to act on.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from ...core.keys import WHEEL_LINES, Click, Key, Paste, Scroll, is_wheel
from ...core.patched import Content
from ...core.state import TAB, Field, Lines, Model, clamp, line_bounds, lines_of
from ...render.text import char_width
from . import registers as regs
from .motions import (
    COMMAND,
    EXCLUSIVE,
    INCLUSIVE,
    INCOMPLETE,
    INSERT,
    LINEWISE,
    MOTIONS,
    NORMAL,
    TEXT_OBJECTS,
    VISUAL,
    VISUAL_BLOCK,
    VISUAL_LINE,
    VISUAL_MODES,
    after_cursor,
    big_cls,
    clamp_normal,
    count_prefix,
    first_blank,
    goto_line,
    insert_at,
    join_lines,
    key_seq,
    keys_of,
    last_line,
    line_no,
    lookup,
    nth_line,
    open_line,
    redo_steps,
    repeated,
    replace_char,
    replace_span,
    search_text,
    swap_case,
    times,
    toggle_case,
    undo_steps,
    vertical,
    word_end,
    word_forward,
    word_object,
)

OPERATORS = frozenset("dcy><")
FINDS = frozenset("fFtT")  # the motions ; and , repeat
NEVER_FAIL = frozenset({"0", "^", "$", "home", "end", "g", "G", "H", "M", "L", "'", "`"})  # staying put is fine
ESCAPES = ("esc", "ctrl+[")
END_COLUMN = 1 << 30  # "$" keeps the cursor at the end of every line it moves to
DEFAULT_ROWS = 20  # visible rows assumed for scrolling and ctrl+d/ctrl+u until the app sets `rows`
HERE: Any = object()  # click tag of a ModalEditor text row: (HERE, line, x of `first`, first column, last column)
_EX = re.compile(r"([A-Za-z]+)(!?)\s*(.*)")
_SUBSTITUTE = re.compile(r"(%?)s/((?:\\/|[^/])*)/((?:\\/|[^/])*)/?(g?)")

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


def feed(state: ModalEditorState, keys: str) -> ModalEditorState:
    """Apply the keys of `keys_of(keys)` one by one (tests, docs and mappings)."""
    for k in keys_of(keys):
        state = state.handle(Key(k))
    return state


ALIASES = {"x": "dl", "X": "dh", "D": "d$", "C": "c$", "s": "cl", "S": "cc", "Y": "yy"}


# ---------------------------------------------------------------- the state


class ModalEditorState(Model):
    """Text, mode and history of a modal editor, drawn by `ModalEditor`.

        ModalEditorState().load("print('hi')")
        state.map(" f", fn)           # normal-mode mapping: fn(state) -> state
    """

    buffer: Field = Field("", cursor=0, multiline=True)
    mode: str = NORMAL
    pending: tuple[str, ...] = ()  # keys of an unfinished normal-mode command ("2d", "g", "di")
    register: str = ""  # the unnamed register (yank, delete, change)
    linewise: bool = False  # the register holds whole lines
    blockwise: bool = False  # the register holds a block (one piece per line)
    registers: tuple[tuple[str, str, str], ...] = ()  # (name, text, kind) of "0-"9, "a-"z and "-
    use_register: str = ""  # the register typed with '"' for the command running now
    marks: tuple[tuple[str, int, int], ...] = ()  # (name, line, column); "'" is the position before the last jump
    marks_for: Content = ""  # the text the marks refer to (they follow the lines added or removed since)
    macro_into: str = ""  # the register a macro is being recorded into ("" when not recording)
    macro_keys: tuple[str, ...] = ()  # keys of the macro being recorded
    last_macro: str = ""  # the register @@ replays
    macro_depth: int = 0  # macros running inside each other right now
    failed: bool = False  # the last motion could not move (j on the last line, f with no match): a macro stops
    block_insert: tuple | None = None  # (first, last, column, pad, line) of an I, A or c on a block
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

    keeps = ("tab",)  # tab indents in insert mode (in normal mode it moves the focus)
    hints = (("i", "insert"), ("esc", "normal"), (":", "command"))

    def __post_init__(self) -> None:
        if not self.buffer.multiline:
            object.__setattr__(self, "buffer", self.buffer.set(multiline=True))

    # ------------------------------------------------------------ reading

    @property
    def text(self) -> str:
        return self.buffer.value

    @property
    def content(self) -> Content:
        """The text for code that runs on every key or frame: not copied by an edit (see `Field.content`)."""
        return self.buffer.content

    @property
    def cursor(self) -> int:
        return self.buffer.cursor

    @property
    def lines(self) -> Lines:
        """The text's line index (`lines.count`, `lines.start(n)`, `lines.window(a, b)`), built once per text."""
        return lines_of(self.content)

    @property
    def position(self) -> tuple[int, int]:
        """(line, column) of the cursor, 0-based."""
        lines = self.lines
        line = lines.line_of(self.cursor)
        return line, self.cursor - lines.start(line)

    def visual_span(self) -> tuple[int, int] | None:
        """The selected [start, end) in visual modes (visual-line: whole lines), else None."""
        t, c = self.content, self.cursor
        a, b = min(self.anchor, c), max(self.anchor, c)
        if self.mode == VISUAL:
            return a, min(len(t), b + 1)
        if self.mode == VISUAL_LINE:
            return line_bounds(t, a)[0], line_bounds(t, b)[1]
        return None

    def block(self) -> tuple[int, int, int, int | None] | None:
        """(first line, last line, first column, end column or None: to the line ends) in visual-block mode."""
        if self.mode != VISUAL_BLOCK:
            return None
        wanted = None if self.column == END_COLUMN else self.column
        return regs.block_bounds(self.content, self.anchor, self.cursor, wanted)


    # ------------------------------------------------------------ building

    def load(self, text: str) -> ModalEditorState:
        """A fresh buffer with `text` (no history, not dirty, normal mode)."""
        return self.set(buffer=Field(text, cursor=0, multiline=True), mode=NORMAL, pending=(), top=0, column=0,
                        dirty=False, anchor=0, recording=(), message="", request=None, marks=(), marks_for="",
                        block_insert=None)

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

    def _input(self, msg: Any, name: str | None) -> ModalEditorState | None:
        """The state after a paste, a click or the wheel on the editor, or a key; None when `msg` is not for it."""
        s = self.set(request=None)
        if isinstance(msg, Paste):
            return s._paste(msg)
        if isinstance(msg, Click) and self._ours(msg.target):
            return s._click(msg)
        if is_wheel(msg) and self._ours(msg.target):
            step = msg.delta * WHEEL_LINES
            return s.set(buffer=s.buffer.set(cursor=vertical(s, s.cursor, step)), top=s.top + step)
        return s._key(name) if isinstance(name, str) else None

    def handle(self, msg: Any) -> ModalEditorState:
        name = getattr(msg, "name", None) if isinstance(msg, Key) else None
        if self.macro_into and name == "q" and self.mode not in (INSERT, COMMAND) and not self.pending:
            registers = regs.write(self.registers, self.macro_into, regs.key_text(self.macro_keys))
            return self.set(macro_into="", macro_keys=(), registers=registers, request=None)
        s = self._input(msg, name)
        if s is None:
            return self
        s = s._settle(dirty=s.dirty or s.content != self.content)
        if s.marks and s.marks_for is not s.content:
            s = s.set(marks=regs.follow(s.marks, s.marks_for, s.content), marks_for=s.content)
        if self.macro_into and s.macro_into == self.macro_into:  # what nested replays recorded is dropped here
            typed: tuple[str, ...] = (name,) if name else ()
            if isinstance(msg, Paste):
                typed = regs.pasted_keys(msg.text, inserting=self.mode == INSERT)
            s = s.set(macro_keys=(*self.macro_keys, *typed))
        return s

    # ------------------------------------------------------------ dispatch

    def _ours(self, target: Any) -> bool:
        return isinstance(target, tuple) and len(target) == 5 and target[0] is HERE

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
            buf = buf.set(cursor=clamp_normal(buf.content, buf.cursor), anchor=None)
        line = line_no(buf.content, buf.cursor)
        top = max(0, clamp(self.top, line - max(1, self.rows) + 1, line))
        return self.set(buffer=buf, top=top, dirty=dirty)

    def _collapse(self, depth: int) -> ModalEditorState:
        """The undo steps pushed since `depth` become one (a change undoes at once).
        shortcut: at the history limit (200 steps) the old steps shift and the change stays split; fine for edits."""
        return self.set(buffer=self.buffer.squash(depth))

    def _normal_key(self, name: str) -> ModalEditorState:
        keys = (*self.pending, name)
        if name == "esc":
            return self.set(pending=(), mode=NORMAL)
        parsed = self._parse(keys)
        if parsed is INCOMPLETE:
            return self.set(pending=keys)
        s = self.set(pending=(), message="", failed=False)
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
        count, i = count_prefix(keys)
        rest = keys[i:]
        if rest[:1] != ('"',):
            return self._command(count, rest)
        if len(rest) == 1:
            return INCOMPLETE
        if rest[1] not in regs.REGISTERS:
            return None
        more, j = count_prefix(rest[2:])
        parsed, name = self._command(times(count, more), rest[2 + j:]), rest[1]
        if not isinstance(parsed, _Parsed):
            return parsed
        return _Parsed(lambda s: parsed.run(s.set(use_register=name)).set(use_register=""), parsed.change,
                       parsed.column)

    def _command(self, count: int | None, rest: tuple[str, ...]) -> Any:
        """What a command after its count (and register) means."""
        if not rest:
            return INCOMPLETE
        if self.mode != NORMAL:
            return self._parse_visual(count, rest)
        mapped = self._mapped(rest)
        if mapped is not None:
            return mapped
        if len(rest) == 1 and rest[0] in ALIASES:
            return self._command(count, key_seq(ALIASES[rest[0]]))
        if rest[:2] == ("g", "~"):
            return _operator("~", count, rest[2:])
        if rest[0] in OPERATORS:
            return _operator(rest[0], count, rest[1:])
        found = lookup(ACTIONS, rest)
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

    def _mark_jump(self) -> ModalEditorState:
        """Remember where the cursor is before a jump ('' and `` come back)."""
        return self.set(marks=regs.set_mark(self.marks, "'", self.position), marks_for=self.content)

    # ------------------------------------------------------------ insert and command modes

    def _insert_key(self, name: str) -> ModalEditorState:
        if name in ESCAPES:
            return self._leave_insert()
        key = Key(name)
        if not self.buffer.handles(key):
            return self
        return self.set(buffer=self.buffer.handle(key), recording=(*self.recording, name) if self.recording else ())

    def _leave_insert(self) -> ModalEditorState:
        t, c = self.content, self.cursor
        back = c - 1 if c > line_bounds(t, c)[0] else c
        done = self.set(mode=NORMAL, buffer=self.buffer.set(cursor=back, typing=False), recording=())
        done = done.set(column=done.position[1])
        if self.block_insert:
            done = regs.block_finish(done)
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
        _, line, x, first, last = msg.target
        t = self.content
        start = nth_line(t, line)
        end = min(line_bounds(t, start)[1], start + last)
        i, used = start + first, 0
        while i < end and used + char_width(t[i]) <= msg.x - x:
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
        moved = s._mark_jump()._move(found)
        return moved.set(column=moved.position[1])

    def _ex(self, line: str) -> ModalEditorState:
        line = line.strip()
        if not line:
            return self
        if line.isdigit():
            return self._mark_jump()._move(goto_line(self, self.cursor, int(line), ""))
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
        if name in ("reg", "registers", "di", "display"):
            return self.set(message=regs.listing(self, args.replace(" ", "")))
        if name == "marks":
            return self.set(message=regs.mark_listing(self))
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
            a, b = line_bounds(t, a)[0], line_bounds(t, max(a, b - 1) if not linewise else b)[1]
        text = t[a:b] + ("\n" if linewise else "")
        if op in "<>":
            return self._indent(a, b, op == ">")
        if op == "~":
            return self.set(buffer=replace_span(self.buffer, a, b, swap_case(t[a:b])).set(cursor=a))
        s = regs.keep(self, text, regs.LINE if linewise else regs.CHAR, yank=op == "y")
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
            out = [line[min(len(TAB), len(line) - len(line.lstrip(" "))):] for line in lines]
        buf = replace_span(self.buffer, a, b, "\n".join(out))
        return self.set(buffer=buf.set(cursor=first_blank(buf.value, a)), mode=NORMAL)


# ---------------------------------------------------------------- parsing helpers


def _motion(keys: tuple[str, ...], count: int | None, apply: Callable[..., ModalEditorState]) -> Any:
    """Parse a motion; `apply(state, start, target, kind)` runs once it is complete."""
    found = lookup(MOTIONS, keys)
    if found is None or found is INCOMPLETE:
        return found
    motion, ch = found

    def run(s: ModalEditorState) -> ModalEditorState:
        target = motion.fn(s, s.cursor, count, ch)
        if keys[0] in FINDS:
            s = s.set(last_find=(keys[0], ch))
        if target is None or (target == s.cursor and keys[0] not in NEVER_FAIL):
            s = s.set(failed=True)
        if target is None:
            return s
        return apply(s._mark_jump() if motion.jump else s, s.cursor, target, motion.kind)
    return _Parsed(run, column=motion.column)


def _operator(op: str, count: int | None, tail: tuple[str, ...]) -> Any:
    more, j = count_prefix(tail)
    rest, n = tail[j:], times(count, more)
    if not rest:
        return INCOMPLETE
    change = op != "y"
    if rest == (op,) or (op == "~" and rest == ("g", "~")):
        return _Parsed(lambda s: _lines(s, op, n or 1), change)
    if rest[0] in "ia":
        if len(rest) == 1:
            return INCOMPLETE
        obj = TEXT_OBJECTS.get(rest[1]) if len(rest) == 2 else None
        return None if obj is None else _Parsed(lambda s: _object(s, op, obj, rest[0] == "i"), change)
    if op == "c" and rest in (("w",), ("W",)):
        return _Parsed(lambda s: _change_word(s, n, rest == ("W",)), True)
    parsed = _motion(rest, n, lambda s, a, b, kind: _ranged(s, op, a, b, kind))
    return _Parsed(parsed.run, change) if isinstance(parsed, _Parsed) else parsed


def _change_word(s: ModalEditorState, n: int | None, big: bool) -> ModalEditorState:
    """"cw" on a word changes to its end (like "ce" but stopping on the current word), as in Vim; "cW" likewise."""
    t, c = s.text, s.cursor
    forward = partial(word_forward, cls=big_cls) if big else word_forward
    ends = partial(word_end, cls=big_cls) if big else word_end
    if c >= len(t) or t[c].isspace():
        return s.operate("c", c, repeated(forward)(s, c, n, ""), False)
    end = ends(t, c - 1)
    for _ in range((n or 1) - 1):
        end = ends(t, end)
    return s.operate("c", c, min(len(t), end + 1), False)


def _lines(s: ModalEditorState, op: str, n: int) -> ModalEditorState:
    t, c = s.text, s.cursor
    last = nth_line(t, min(line_no(t, c) + n - 1, last_line(t)))
    if op == "c":
        a, b = line_bounds(t, c)[0], line_bounds(t, last)[1]
        s = regs.keep(s, t[a:b] + "\n", regs.LINE, yank=False)
        return s.set(buffer=replace_span(s.buffer, a, b, ""), mode=INSERT)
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
    elif kind == EXCLUSIVE and b > a and line_no(t, a) != line_no(t, b) and b == line_bounds(t, b)[0]:
        b -= 1  # "dw" on the last word of a line stops at the line break
    return s.operate(op, a, b, False)


# ---------------------------------------------------------------- actions (the simple edits are in motions)


def _dot(s: ModalEditorState, n, ch) -> ModalEditorState:
    keys = s.last_change
    if not keys:
        return s
    if n:
        _, i = count_prefix(keys)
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
        return s.set(mode=mode, anchor=s.anchor if s.mode in VISUAL_MODES else s.cursor)
    return fn


ACTIONS: dict[tuple[str, ...], Action] = {key_seq(k): a for k, a in {
    "i": Action(insert_at(lambda t, c: c), True), "a": Action(insert_at(after_cursor), True),
    "I": Action(insert_at(first_blank), True), "A": Action(insert_at(lambda t, c: line_bounds(t, c)[1]), True),
    "o": Action(open_line(True), True), "O": Action(open_line(False), True),
    "p": Action(regs.put(False), True), "P": Action(regs.put(True), True),
    "r": Action(replace_char, True, True), "~": Action(toggle_case, True), "J": Action(join_lines(True), True),
    "gJ": Action(join_lines(False), True), "u": Action(undo_steps), "ctrl+r": Action(redo_steps), ".": Action(_dot),
    "*": Action(_star), ":": Action(_prompt(":")), "/": Action(_prompt("/")), "?": Action(_prompt("?")),
    "v": Action(_visual(VISUAL)), "V": Action(_visual(VISUAL_LINE)), "ctrl+v": Action(_visual(VISUAL_BLOCK)),
    "m": Action(regs.mark_here, takes_char=True), "q": Action(regs.record, takes_char=True),
    "@": Action(regs.replay, takes_char=True),
}.items()}


def _visual_op(op: str):
    def fn(s: ModalEditorState) -> ModalEditorState:
        if s.mode == VISUAL_BLOCK:
            return regs.block_operate(s, op)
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
    "o": _swap, "v": _visual(VISUAL), "V": _visual(VISUAL_LINE), "ctrl+v": _visual(VISUAL_BLOCK),
    ":": lambda s: _prompt(":")(s, None, ""), "I": regs.block_insert(False), "A": regs.block_insert(True),
}


def _first_keys() -> frozenset[str]:
    """Keys that start a built-in normal or visual command (for `handles`)."""
    tables = (*MOTIONS, *ACTIONS, *map(key_seq, ALIASES), *map(key_seq, VISUAL_ACTIONS))
    return frozenset(seq[0] for seq in tables) | OPERATORS | {"esc", "ctrl+[", '"'}
