"""Converte bytes da entrada do terminal em mensagens: Key, Click, Release, Scroll, MouseMove e Paste."""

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
class Release:
    """Botão solto (fim de um clique ou de um arrasto). `target` é o `id` do nó desenhado ali, ou None."""

    x: int
    y: int
    button: str | None = "left"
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


Event = Union[Key, Click, Release, Scroll, MouseMove, Paste]
PASTE_START, PASTE_END = "\x1b[200~", "\x1b[201~"
_BUTTONS = {0: "left", 1: "middle", 2: "right"}


def _mouse(params: str, pressed: bool) -> Event | None:
    """SGR 1006: params 'b;x;y' (coordenadas começam em 1); `pressed` False é o 'm' minúsculo (soltou)."""
    try:
        b, x, y = (int(v) for v in params.split(";"))
    except ValueError:
        return None
    x, y = x - 1, y - 1
    if b & 64:
        return Scroll(x, y, 1 if b & 1 else -1) if pressed else None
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


# Bytes de controle com nome próprio. 0x08 fica como backspace comum: muitos terminais mandam esse
# byte em ctrl+backspace, mas outros mandam no backspace simples ("backspace manda ^H"), e tratar como
# "apagar palavra" faria cada backspace apagar uma palavra inteira. Para apagar a palavra anterior
# use ctrl+w ou alt+backspace, que todo terminal informa.
_CONTROL = {"\r": "enter", "\n": "enter", "\t": "tab", "\x7f": "backspace", "\x08": "backspace",
            "\x00": "ctrl+space"}


def _plain(c: str) -> Key:
    """Um caractere fora de sequência de escape: controle (ctrl+x) ou texto."""
    name = _CONTROL.get(c)
    if name is None:
        name = "ctrl+" + chr(ord(c) + 96) if ord(c) < 32 else c
    return Key(name)


def _escape(s: str, i: int) -> tuple[Event | None, int]:
    """Lê a sequência que começa no ESC em s[i]. Devolve (evento ou None, próxima posição)."""
    n = len(s)
    if i + 1 >= n or s[i + 1] == "\x1b":
        return Key("esc"), i + 1
    nx = s[i + 1]
    if nx in "\x7f\x08":
        return Key("alt+backspace"), i + 2
    if nx not in "[O":
        return Key("alt+" + nx), i + 2
    j = i + 2
    while j < n and not ("\x40" <= s[j] <= "\x7e"):
        j += 1
    if j >= n:
        return Key("esc"), i + 1
    if s[i + 2 : i + 3] == "<" and s[j] in "Mm":
        return _mouse(s[i + 3 : j], s[j] == "M"), j + 1
    name = _csi(s[i + 1 : j + 1])
    return (Key(name) if name else None), j + 1


class KeyParser:
    def __init__(self) -> None:
        self._dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._paste: list[str] | None = None  # trechos de uma colagem que ainda não terminou

    def feed(self, data: bytes) -> list[Event]:
        s = self._dec.decode(data)
        events: list[Event] = []
        i = 0
        while i < len(s):
            event, i = self._step(s, i)
            if event is not None:
                events.append(event)
        return events

    def _step(self, s: str, i: int) -> tuple[Event | None, int]:
        """Lê um evento a partir de s[i]. Devolve (evento ou None, próxima posição)."""
        if self._paste is not None:
            return self._pasting(s, i)
        if s.startswith(PASTE_START, i):
            self._paste = []
            return None, i + len(PASTE_START)
        if s[i] == "\x1b":
            return _escape(s, i)
        return _plain(s[i]), i + 1

    def _pasting(self, s: str, i: int) -> tuple[Event | None, int]:
        """Dentro de uma colagem: junta tudo até o marcador de fim (que pode vir noutro `feed`)."""
        end = s.find(PASTE_END, i)
        if end < 0:
            self._paste.append(s[i:])
            return None, len(s)
        text = "".join(self._paste) + s[i:end]
        self._paste = None
        return Paste(text), end + len(PASTE_END)
