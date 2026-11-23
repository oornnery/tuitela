"""Converte bytes da entrada do terminal em mensagens: Key, Click, Scroll e MouseMove."""

from __future__ import annotations

import codecs
from collections.abc import Hashable
from dataclasses import dataclass
from typing import Union


@dataclass(frozen=True, slots=True)
class Key:
    """Uma tecla. Caracteres comuns usam o próprio caractere ("a", "+", " ");
    especiais usam nomes ("enter", "up", "ctrl+c", "shift+tab", ...)."""

    name: str

    @property
    def char(self) -> str | None:
        return self.name if len(self.name) == 1 else None

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True, slots=True)
class Click:
    """Clique (botão apertado). `target` é o `id` do nó desenhado ali, ou None."""

    x: int
    y: int
    button: str = "left"
    target: Hashable | None = None


@dataclass(frozen=True, slots=True)
class Scroll:
    """Roda do mouse: delta -1 sobe, +1 desce."""

    x: int
    y: int
    delta: int
    target: Hashable | None = None


@dataclass(frozen=True, slots=True)
class MouseMove:
    """Movimento com botão apertado (arrastar) ou, com `App(hover=True)`, sem botão."""

    x: int
    y: int
    button: str | None = None
    target: Hashable | None = None


@dataclass(frozen=True, slots=True)
class Paste:
    """Texto colado de uma vez (bracketed paste): não vira uma tecla por caractere."""

    text: str


Event = Union[Key, Click, Scroll, MouseMove, Paste]
PASTE_START, PASTE_END = "\x1b[200~", "\x1b[201~"
_BUTTONS = {0: "left", 1: "middle", 2: "right"}


def _mouse(params: str, pressed: bool) -> Event | None:
    """SGR 1006: params 'b;x;y' (coordenadas começam em 1)."""
    try:
        b, x, y = (int(v) for v in params.split(";"))
    except ValueError:
        return None
    x, y = x - 1, y - 1
    if b & 64:
        return Scroll(x, y, 1 if b & 1 else -1)
    button = _BUTTONS.get(b & 3)
    if b & 32:
        return MouseMove(x, y, button)
    if pressed and button:
        return Click(x, y, button)
    return None


_FINAL = {"A": "up", "B": "down", "C": "right", "D": "left", "H": "home", "F": "end",
          "P": "f1", "Q": "f2", "R": "f3", "S": "f4", "Z": "shift+tab"}
_TILDE = {"1": "home", "2": "insert", "3": "delete", "4": "end", "5": "pgup", "6": "pgdn",
          "7": "home", "8": "end", "15": "f5", "17": "f6", "18": "f7", "19": "f8",
          "20": "f9", "21": "f10", "23": "f11", "24": "f12"}


def _modifiers(code: str) -> str:
    try:
        m = int(code) - 1
    except ValueError:
        return ""
    names = [n for bit, n in ((4, "ctrl"), (2, "alt"), (1, "shift")) if m & bit]
    return "+".join(names) + "+" if names else ""


def _csi(seq: str) -> str | None:
    """seq sem o ESC inicial, ex.: '[A', '[1;5C', '[3~', 'OP'."""
    final = seq[-1]
    params = seq[1:-1].split(";") if len(seq) > 2 else []
    if final == "~":
        name = _TILDE.get(params[0]) if params else None
        if name and len(params) > 1:
            name = _modifiers(params[1]) + name
        return name
    name = _FINAL.get(final)
    if name and len(params) > 1:
        name = _modifiers(params[1]) + name
    return name


class KeyParser:
    def __init__(self) -> None:
        self._dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._paste: list[str] | None = None  # trechos de uma colagem que ainda não terminou

    def feed(self, data: bytes) -> list[Event]:
        s = self._dec.decode(data)
        keys: list[Event] = []
        i, n = 0, len(s)
        while i < n:
            if self._paste is not None:  # dentro de uma colagem: junta tudo até o marcador de fim
                end = s.find(PASTE_END, i)
                if end < 0:
                    self._paste.append(s[i:])
                    break
                keys.append(Paste("".join(self._paste) + s[i:end]))
                self._paste = None
                i = end + len(PASTE_END)
                continue
            if s.startswith(PASTE_START, i):
                self._paste = []
                i += len(PASTE_START)
                continue
            c = s[i]
            if c == "\x1b":
                if i + 1 >= n or s[i + 1] == "\x1b":
                    keys.append(Key("esc"))
                    i += 1
                    continue
                nx = s[i + 1]
                if nx in "[O":
                    j = i + 2
                    while j < n and not ("\x40" <= s[j] <= "\x7e"):
                        j += 1
                    if j >= n:
                        keys.append(Key("esc"))
                        i += 1
                        continue
                    if s[i + 2 : i + 3] == "<" and s[j] in "Mm":
                        ev = _mouse(s[i + 3 : j], s[j] == "M")
                        if ev:
                            keys.append(ev)
                        i = j + 1
                        continue
                    name = _csi(s[i + 1 : j + 1])
                    if name:
                        keys.append(Key(name))
                    i = j + 1
                    continue
                keys.append(Key("alt+" + nx))
                i += 2
                continue
            if c in "\r\n":
                keys.append(Key("enter"))
            elif c == "\t":
                keys.append(Key("tab"))
            elif c in "\x7f\x08":
                keys.append(Key("backspace"))
            elif c == "\x00":
                keys.append(Key("ctrl+space"))
            elif ord(c) < 32:
                keys.append(Key("ctrl+" + chr(ord(c) + 96)))
            else:
                keys.append(Key(c))
            i += 1
        return keys


def edit(value: str, cursor: int, key: Key) -> tuple[str, int]:
    """Aplica uma tecla a um campo de texto. Use junto com o componente Input."""
    k = key.name
    if len(k) == 1:
        return value[:cursor] + k + value[cursor:], cursor + 1
    if k == "backspace" and cursor > 0:
        return value[: cursor - 1] + value[cursor:], cursor - 1
    if k == "delete":
        return value[:cursor] + value[cursor + 1 :], cursor
    if k == "left":
        return value, max(0, cursor - 1)
    if k == "right":
        return value, min(len(value), cursor + 1)
    if k in ("home", "ctrl+a"):
        return value, 0
    if k in ("end", "ctrl+e"):
        return value, len(value)
    if k == "ctrl+u":
        return value[cursor:], 0
    if k == "ctrl+w":
        head = value[:cursor].rstrip()
        cut = head.rfind(" ") + 1
        return value[:cut] + value[cursor:], cut
    return value, cursor


def _line_bounds(value: str, cursor: int) -> tuple[int, int]:
    start = value.rfind("\n", 0, cursor) + 1
    end = value.find("\n", cursor)
    return start, len(value) if end < 0 else end


def edit_area(value: str, cursor: int, key: Key) -> tuple[str, int]:
    """Como `edit`, para texto com várias linhas (use com TextArea)."""
    k = key.name
    if k == "enter":
        return value[:cursor] + "\n" + value[cursor:], cursor + 1
    if k == "tab":
        return value[:cursor] + "    " + value[cursor:], cursor + 4
    start, end = _line_bounds(value, cursor)
    if k in ("up", "down"):
        column = cursor - start
        if k == "up":
            if start == 0:
                return value, 0
            ps, pe = _line_bounds(value, start - 1)
        else:
            if end == len(value):
                return value, len(value)
            ps, pe = _line_bounds(value, end + 1)
        return value, min(ps + column, pe)
    if k in ("home", "ctrl+a"):
        return value, start
    if k in ("end", "ctrl+e"):
        return value, end
    if k == "ctrl+u":
        return value[:start] + value[cursor:], start
    return edit(value, cursor, key)
