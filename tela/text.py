"""Medição de largura, quebra e corte de texto no terminal."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

_ZERO_WIDTH = {0x200B, 0x200C, 0x200D, 0xFE0E, 0xFE0F}


@lru_cache(maxsize=8192)
def char_width(ch: str) -> int:
    """Quantas colunas um caractere ocupa (0, 1 ou 2)."""
    o = ord(ch)
    if o < 0x20 or 0x7F <= o < 0xA0:
        return 0
    if o < 0x300:
        return 1
    if o in _ZERO_WIDTH or unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    if 0x1F300 <= o <= 0x1FAFF:
        return 2
    return 1


def str_width(s: str) -> int:
    if s.isascii():
        return len(s)
    return sum(char_width(c) for c in s)


def clusters(s: str) -> list[tuple[str, int]]:
    """Divide em células: (texto, largura). Caracteres de largura 0 grudam no anterior."""
    if s.isascii():
        return [(c, 1) for c in s]
    out: list[tuple[str, int]] = []
    for ch in s:
        w = char_width(ch)
        if w == 0:
            if out:
                c, cw = out[-1]
                out[-1] = (c + ch, cw)
            continue
        out.append((ch, w))
    return out


def truncate(s: str, width: int, ellipsis: str = "…") -> str:
    if str_width(s) <= width:
        return s
    if width <= 0:
        return ""
    acc: list[str] = []
    used = 0
    limit = width - str_width(ellipsis)
    for c, w in clusters(s):
        if used + w > limit:
            break
        acc.append(c)
        used += w
    return "".join(acc) + ellipsis


def _hard_cut(s: str, a: int, b: int, width: int) -> int:
    """Índice onde cortar s[a:b] para caber em `width` colunas (pelo menos 1 caractere)."""
    used = 0
    pos = a
    for c, w in clusters(s[a:b]):
        if used + w > width and pos > a:
            break
        used += w
        pos += len(c)
        if used >= width:
            break
    return pos


def _rstrip(s: str, a: int, b: int) -> tuple[int, int]:
    while b > a and s[b - 1].isspace():
        b -= 1
    return a, b


_TOKENS = re.compile(r"\s+|\S+")


def wrap_ranges(s: str, width: int) -> list[tuple[int, int]]:
    """Como `wrap`, mas devolve (início, fim) de cada linha em `s` (sem expandir tabs)."""
    if width <= 0:
        return []
    out: list[tuple[int, int]] = []
    base = 0
    for para in s.split("\n"):
        end = base + len(para)
        if str_width(para) <= width:
            out.append((base, end))
            base = end + 1
            continue
        start = len(out)
        ls: int | None = None
        le = lw = 0
        for m in _TOKENS.finditer(para):
            a, b = base + m.start(), base + m.end()
            word = m.group()
            ww = str_width(word)
            if lw + ww <= width:
                if ls is None:
                    ls = a
                le, lw = b, lw + ww
                continue
            if word.isspace():
                out.append(_rstrip(s, ls, le) if ls is not None else (a, a))
                ls, lw = None, 0
                continue
            if ls is not None:
                out.append(_rstrip(s, ls, le))
            while ww > width:
                cut = _hard_cut(s, a, b, width)
                out.append((a, cut))
                a = cut
                ww = str_width(s[a:b])
            ls, le, lw = (a, b, ww) if a < b else (None, 0, 0)
        if ls is not None:
            out.append(_rstrip(s, ls, le))
        elif len(out) == start:
            out.append((end, end))
        base = end + 1
    return out


def wrap(s: str, width: int) -> list[str]:
    """Quebra por palavras; palavras maiores que a largura são cortadas."""
    s = s.expandtabs(4)
    return [s[a:b] for a, b in wrap_ranges(s, width)]


def fit(s: str, a: int, b: int, width: int) -> tuple[int, bool]:
    """Fim do trecho s[a:b] que cabe em `width`; True se precisa de reticências."""
    if str_width(s[a:b]) <= width:
        return b, False
    if width <= 0:
        return a, False
    used, pos = 0, a
    for c, w in clusters(s[a:b]):
        if used + w > width - 1:
            break
        used += w
        pos += len(c)
    return pos, True
