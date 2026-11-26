"""Turn terminal input bytes into messages: Key, Click, Release, Scroll, MouseMove, Paste, FocusIn and FocusOut.

Understands the legacy VT sequences and the kitty keyboard protocol (CSI u, "disambiguate" level), which
tells apart keys the legacy encoding merges: ctrl+i and tab, shift+enter, ctrl+backspace, ctrl+shift+a.
"""

from __future__ import annotations

import codecs
from dataclasses import dataclass
from typing import Any, Union

# key tables the widgets share
ROW_STEPS = {"up": -1, "k": -1, "down": 1, "j": 1, "pgup": -10, "pgdn": 10}  # rows moved in a list, tree or table
SIDE_STEPS = {"left": -1, "h": -1, "right": 1, "l": 1}  # items moved in a row: tabs, pages, steps, columns
PICK_KEYS = ("enter", " ")  # pick, press or toggle the focused item
TAB_KEYS = {"tab": 1, "shift+tab": -1}  # focus steps
WHEEL_LINES = 3  # lines one wheel notch scrolls
WHEEL_COLUMNS = 4  # columns one notch of the sideways wheel scrolls


@dataclass(frozen=True, slots=True)
class Key:
    """A key. Plain characters use the character itself ("a", "+", " ");
    special keys use names ("enter", "up", "ctrl+c", "shift+tab", ...)."""

    name: str

    @property
    def char(self) -> str | None:
        return self.name if len(self.name) == 1 else None

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True, slots=True)
class Click:
    """Click (button pressed). `target` is the `id` of the node drawn there, or None."""

    x: int
    y: int
    button: str = "left"
    target: Any = None


@dataclass(frozen=True, slots=True)
class Press:
    """Click target that stands for a key: clicking it reaches the app as `Key(key)`.
    The shortcut lines (`Help`, `Footer`) use it, so every shortcut shown on screen is also a button."""

    key: str


@dataclass(frozen=True, slots=True)
class Copies:
    """Click target that copies `text` to the clipboard: the app does it and shows a toast, with no code
    in your update. Markdown code blocks use it for their copy button."""

    text: str
    label: str = "copied"
    tip: str = "click to copy"  # shown next to the pointer while it is over the button (needs App(hover=True))


@dataclass(frozen=True, slots=True)
class Release:
    """Button released (end of a click or a drag). `target` is the `id` of the node drawn there, or None."""

    x: int
    y: int
    button: str | None = "left"
    target: Any = None


@dataclass(frozen=True, slots=True)
class Scroll:
    """Mouse wheel: delta -1 scrolls up, +1 down. `sideways` (shift + wheel, or a wheel tilted left and right):
    -1 scrolls left, +1 right."""

    x: int
    y: int
    delta: int
    target: Any = None
    sideways: bool = False


def side_name(msg: Any) -> str | None:
    """The key name of `msg`, with the sideways wheel read as the arrow it stands for ("left" or "right")."""
    if isinstance(msg, Scroll):
        return ("right" if msg.delta > 0 else "left") if msg.sideways else None
    return getattr(msg, "name", None)


def is_wheel(msg: Any) -> bool:
    """The wheel up or down (not sideways)."""
    return isinstance(msg, Scroll) and not msg.sideways


def row_step(msg: Any, index: int, count: int) -> int | None:
    """The marked row after a list key (↑/↓, k/j, pgup/pgdn, home/end) or the wheel, kept among `count` rows;
    None when `msg` moves nothing. Lists, tables, trees, radio groups and dropdowns share it."""
    if isinstance(msg, Scroll):
        if msg.sideways:  # rows go up and down only
            return None
        new = index + msg.delta
    else:
        name = getattr(msg, "name", None)
        if name not in ROW_STEPS and name not in ("home", "end"):
            return None
        new = 0 if name == "home" else count - 1 if name == "end" else index + ROW_STEPS[name]
    return max(0, min(new, count - 1))


@dataclass(frozen=True, slots=True)
class MouseMove:
    """Movement with a button pressed (dragging) or, with `App(hover=True)`, without one."""

    x: int
    y: int
    button: str | None = None
    target: Any = None


@dataclass(frozen=True, slots=True)
class Paste:
    """Text pasted at once (bracketed paste): it does not become one key per character."""

    text: str


@dataclass(frozen=True, slots=True)
class FocusIn:
    """The terminal window gained focus (with `App(focus_events=True)`)."""


@dataclass(frozen=True, slots=True)
class FocusOut:
    """The terminal window lost focus (with `App(focus_events=True)`): e.g. pause animations."""


Event = Union[Key, Click, Release, Scroll, MouseMove, Paste, FocusIn, FocusOut]
PASTE_START, PASTE_END = "\x1b[200~", "\x1b[201~"
_BUTTONS = {0: "left", 1: "middle", 2: "right"}
WHEEL_TILT, WHEEL_SHIFT = 2, 4  # bits of a wheel event: tilted left/right, shift held


def _mouse(params: str, pressed: bool) -> Event | None:
    """SGR 1006: params 'b;x;y' (coordinates start at 1); `pressed` False is the lowercase 'm' (released)."""
    try:
        b, x, y = (int(v) for v in params.split(";"))
    except ValueError:
        return None
    x, y = x - 1, y - 1
    if b & 64:  # wheel: 64 up, 65 down, 66 left, 67 right; with shift (+4) up and down scroll sideways
        return Scroll(x, y, 1 if b & 1 else -1, sideways=bool(b & (WHEEL_TILT | WHEEL_SHIFT))) if pressed else None
    button = _BUTTONS.get(b & 3)
    if not pressed:
        return Release(x, y, button)
    if b & 32:
        return MouseMove(x, y, button)
    if button:
        return Click(x, y, button)
    return None


_FINAL = {"A": "up", "B": "down", "C": "right", "D": "left", "H": "home", "F": "end",
          "P": "f1", "Q": "f2", "R": "f3", "S": "f4", "Z": "shift+tab"}
_TILDE = {"1": "home", "2": "insert", "3": "delete", "4": "end", "5": "pgup", "6": "pgdn",
          "7": "home", "8": "end", "11": "f1", "12": "f2", "13": "f3", "14": "f4", "15": "f5", "17": "f6",
          "18": "f7", "19": "f8", "20": "f9", "21": "f10", "23": "f11", "24": "f12"}


SHIFT, ALT, CTRL = 1, 2, 4  # modifier bits (the parameter is 1 + bits; super, caps and num lock are ignored)
# kitty CSI u key codes with their own name; any other code is the character itself
_CSI_U = {27: "esc", 13: "enter", 9: "tab", 127: "backspace", 8: "backspace", 57414: "enter"}
SPACE = 32
FOCUS: dict[str, FocusIn | FocusOut] = {"I": FocusIn(), "O": FocusOut()}
MAX_PENDING = 64  # longest escape sequence kept waiting for the rest of it across reads
ESC_DELAY = 0.05  # seconds the App waits after a read that ended inside a sequence before reading it as is


def _bits(code: str) -> int:
    try:
        return max(0, int(code.split(":", maxsplit=1)[0]) - 1)
    except ValueError:
        return 0


def _prefix(m: int) -> str:
    """'ctrl+alt+shift+' style prefix for the modifier bits, in that order."""
    names = [n for bit, n in ((CTRL, "ctrl"), (ALT, "alt"), (SHIFT, "shift")) if m & bit]
    return "+".join(names) + "+" if names else ""


def _modifiers(code: str) -> str:
    return _prefix(_bits(code))


def _csi_u(params: list[str]) -> str | None:
    """kitty keyboard protocol: 'code[:alternates];modifiers[:event]u'."""
    try:
        code = int(params[0].split(":")[0]) if params and params[0] else 0
    except ValueError:
        return None
    m = _bits(params[1]) if len(params) > 1 else 0
    base = _CSI_U.get(code) or (chr(code) if 0 < code < 0x110000 else None)
    if base is None:
        return None
    if code == SPACE:
        base = "space" if m & (CTRL | ALT | SHIFT) else " "
    if m & SHIFT and not m & CTRL and len(base) == 1 and base.isalpha():
        base, m = base.upper(), m & ~SHIFT  # alt+shift+a arrives as "alt+A", like the legacy encoding
    return _prefix(m) + base


def _csi(seq: str) -> str | None:
    """seq without the leading ESC, e.g. '[A', '[1;5C', '[3~', 'OP', '[99;5u'."""
    final = seq[-1]
    params = seq[1:-1].split(";") if len(seq) > 2 else []
    if params and params[0][:1] in "<=>?":  # private replies (e.g. to a protocol query): not keys
        return None
    if final == "u":
        return _csi_u(params)
    if final == "~":
        name = _TILDE.get(params[0]) if params else None
        if name and len(params) > 1:
            name = _modifiers(params[1]) + name
        return name
    name = _FINAL.get(final)
    if name and len(params) > 1:
        name = _modifiers(params[1]) + name
    return name


# Control bytes with their own name. 0x08 stays a plain backspace: many terminals send this
# byte on ctrl+backspace, but others send it on plain backspace ("backspace sends ^H"), and treating it as
# "delete word" would make every backspace delete a whole word. To delete the previous word
# use ctrl+w or alt+backspace, which every terminal reports.
_CONTROL = {"\r": "enter", "\n": "enter", "\t": "tab", "\x7f": "backspace", "\x08": "backspace",
            "\x00": "ctrl+space"}


def _plain(c: str) -> Key:
    """A character outside an escape sequence: control (ctrl+x) or text."""
    name = _CONTROL.get(c)
    if name is None:
        name = "ctrl+" + chr(ord(c) + 96) if ord(c) < 32 else c
    return Key(name)


def _final(c: str) -> bool:
    return "\x40" <= c <= "\x7e"


def _escape(s: str, i: int, flush: bool) -> tuple[Event | None, int] | None:
    """Read the sequence starting at the ESC in s[i]. Return (event or None, next position), or None when the
    read ended inside it (the rest may come in the next read). `flush`: no more input is coming."""
    n = len(s)
    if i + 1 >= n:
        return None if not flush else (Key("esc"), i + 1)
    nx = s[i + 1]
    if nx == "\x1b":
        return Key("esc"), i + 1
    if nx in "\x7f\x08":
        return Key("alt+backspace"), i + 2
    if nx not in "[O":
        return Key("alt+" + nx), i + 2
    return _sequence(s, i, flush)


def _sequence(s: str, i: int, flush: bool) -> tuple[Event | None, int] | None:
    """The CSI or SS3 sequence that starts at the ESC in s[i]: what `_escape` returns for it."""
    n, nx = len(s), s[i + 1]
    j, end = i + 2, min(n, i + MAX_PENDING)
    while j < end and not _final(s[j]):
        j += 1
    if j >= end:  # no final byte yet: wait for it, unless the sequence is too long to be one
        if end == n and n - i < MAX_PENDING and not flush:
            return None
        return (Key("alt+" + nx), i + 2) if j == i + 2 else (Key("esc"), i + 1)
    if s[i + 2 : i + 3] == "<" and s[j] in "Mm":
        return _mouse(s[i + 3 : j], s[j] == "M"), j + 1
    if nx == "[" and j == i + 2 and s[j] in FOCUS:
        return FOCUS[s[j]], j + 1
    name = _csi(s[i + 1 : j + 1])
    return (Key(name) if name else None), j + 1


def _marker_start(s: str, i: int) -> int:
    """Where a tail of s[i:] that may be the start of PASTE_END begins (len(s) when none does)."""
    for k in range(min(len(PASTE_END) - 1, len(s) - i), 0, -1):
        if s.endswith(PASTE_END[:k]):
            return len(s) - k
    return len(s)


class KeyParser:
    """Bytes read from the terminal to events. A sequence cut by the end of a read waits for the next one;
    `flush` reads what still waits once no more input came (a lone ESC is the esc key)."""

    def __init__(self) -> None:
        self._dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._paste: list[str] | None = None  # chunks of a paste that has not finished yet
        self.pending = ""  # start of a sequence whose end may come in the next read

    def feed(self, data: bytes) -> list[Event]:
        return self._parse(self.pending + self._dec.decode(data), flush=False)

    def flush(self) -> list[Event]:
        """Events for the data still waiting, read as if no more input follows (an open paste keeps waiting)."""
        return self._parse(self.pending, flush=self._paste is None)

    def _parse(self, s: str, flush: bool) -> list[Event]:
        self.pending = ""
        events: list[Event] = []
        i = 0
        while i < len(s):
            step = self._step(s, i, flush)
            if step is None:
                self.pending = s[i:]
                break
            event, i = step
            if event is not None:
                events.append(event)
        return events

    def _step(self, s: str, i: int, flush: bool) -> tuple[Event | None, int] | None:
        """Read one event starting at s[i]. Return (event or None, next position), or None to wait for input."""
        if self._paste is not None:
            return self._pasting(self._paste, s, i)
        if s.startswith(PASTE_START, i):
            self._paste = []
            return None, i + len(PASTE_START)
        if s[i] == "\x1b":
            return _escape(s, i, flush)
        return _plain(s[i]), i + 1

    def _pasting(self, chunks: list[str], s: str, i: int) -> tuple[Event | None, int] | None:
        """Inside a paste: gather everything up to the end marker (which may come in another `feed`)."""
        end = s.find(PASTE_END, i)
        if end < 0:
            tail = _marker_start(s, i)
            if tail == i:  # all that is left may be the start of the end marker
                return None
            chunks.append(s[i:tail])
            return None, tail
        text = "".join(chunks) + s[i:end]
        self._paste = None
        return Paste(text), end + len(PASTE_END)
