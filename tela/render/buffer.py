"""Buffer de células e diff entre frames.

O buffer é plano (duas listas) para que comparar linhas inteiras seja uma
comparação de fatias, feita em C. Só as células alteradas viram saída ANSI.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from functools import lru_cache
from typing import Any

from .geometry import Rect
from .style import DIM, CellStyle, cell_link, sgr
from .text import clusters

Amount = float  # dentro de Buffer, `float` é o método que agenda flutuantes

DEFAULT: CellStyle = (None, None, 0, None)
CONT = ""  # segunda metade de um caractere largo
SHADE = 0.5  # quanto `shade` escurece por padrão (0 nada, 1 preto)
SHADOW = 0.6  # sombra de modais e dropdowns
LINK_OPEN, LINK_CLOSE = "\x1b]8;;{}\x1b\\", "\x1b]8;;\x1b\\"


def mix_sgr(code: str | None, rgb: tuple[int, int, int], t: float) -> str | None:
    """Mistura uma cor SGR truecolor ('38;2;r;g;b') com `rgb`. Devolve None se não for truecolor."""
    if code is None or code[2:5] != ";2;":
        return None
    parts = code.split(";")
    mixed = (round(int(v) + (target - int(v)) * t) for v, target in zip(parts[2:5], rgb, strict=True))
    return ";".join((parts[0], "2", *map(str, mixed)))


@lru_cache(maxsize=4096)
def shade_cell(cs: CellStyle, amount: float) -> CellStyle:
    """Célula escurecida rumo ao preto; sem frente truecolor, ganha DIM."""
    fg, bg, fl, link = cs
    new_fg, new_bg = mix_sgr(fg, (0, 0, 0), amount), mix_sgr(bg, (0, 0, 0), amount)
    return new_fg or fg, new_bg or bg, fl if new_fg else fl | DIM, link


class Buffer:
    __slots__ = ("chars", "floats", "h", "regions", "styles", "w")

    def __init__(self, w: int, h: int, base: CellStyle = DEFAULT) -> None:
        self.w = max(0, w)
        self.h = max(0, h)
        n = self.w * self.h
        self.chars: list[str] = [" "] * n
        self.styles: list[CellStyle] = [base] * n
        # áreas de nós com `id`, na ordem em que foram desenhadas (a última fica por cima)
        self.regions: list[tuple[Hashable, Rect]] = []
        # nós flutuantes (dropdowns, tooltips): desenhados depois da árvore, por cima de tudo
        self.floats: list[tuple[Any, Rect]] = []

    def float(self, node: object, rect: Rect) -> None:
        """Agenda `node` para ser desenhado em `rect` depois da árvore (fica por cima)."""
        self.floats.append((node, rect))

    def target_at(self, x: int, y: int) -> Hashable | None:
        """id do nó desenhado por último na posição (x, y)."""
        for target, r in reversed(self.regions):
            if r.x <= x < r.x + r.w and r.y <= y < r.y + r.h:
                return target
        return None

    def blit(self, src: Buffer, x: int, y: int, src_y: int, h: int, clip: Rect | None = None) -> None:
        """Copia as linhas src_y..src_y+h de `src` para (x, y). Cor None herda o destino."""
        x0, y0, x1, y1 = self._clip(clip)
        for r in range(h):
            sy, dy = src_y + r, y + r
            if not (0 <= sy < src.h and y0 <= dy < y1):
                continue
            for sx in range(src.w):
                dx = x + sx
                if not x0 <= dx < x1:
                    continue
                si, di = sy * src.w + sx, dy * self.w + dx
                cs = src.styles[si]
                fg, bg = cs[0], cs[1]
                old = self.styles[di]
                self.chars[di] = src.chars[si]
                self.styles[di] = (fg if fg is not None else old[0], bg if bg is not None else old[1], cs[2], cs[3])
        dy0 = y - src_y
        view = Rect(max(x, x0), max(y, y0), min(x + src.w, x1) - max(x, x0), min(y + h, y1) - max(y, y0))
        for node, r in src.floats:  # flutuantes de dentro de um Viewport sobem para a tela
            self.floats.append((node, Rect(r.x + x, r.y + dy0, r.w, r.h)))
        for target, r in src.regions:
            moved = Rect(r.x + x, r.y + dy0, r.w, r.h)
            top, bottom = max(moved.y, view.y), min(moved.y + moved.h, view.y + view.h)
            left, right = max(moved.x, view.x), min(moved.x + moved.w, view.x + view.w)
            if top < bottom and left < right:
                self.regions.append((target, Rect(left, top, right - left, bottom - top)))

    def recolor(self, rect: Rect, fn: Callable[[CellStyle], CellStyle]) -> None:
        """Troca o estilo de cada célula da área por `fn(estilo)` (use uma `fn` com cache)."""
        x0, y0, x1, y1 = self._clip(rect)
        styles = self.styles
        for yy in range(y0, y1):
            a, b = yy * self.w + x0, yy * self.w + x1
            styles[a:b] = map(fn, styles[a:b])

    def shade(self, rect: Rect, amount: Amount = SHADE) -> None:
        """Escurece uma área misturando as cores truecolor com preto; as outras ganham DIM."""
        self.recolor(rect, lambda cs: shade_cell(cs, amount))

    def shadow(self, rect: Rect, amount: Amount = SHADOW) -> None:
        """Sombra de um flutuante em `rect`: uma coluna à direita e uma linha abaixo."""
        self.shade(Rect(rect.x + rect.w, rect.y + 1, 1, rect.h), amount)
        self.shade(Rect(rect.x + 1, rect.y + rect.h, rect.w, 1), amount)

    def _clip(self, clip: Rect | None) -> tuple[int, int, int, int]:
        if clip is None:
            return 0, 0, self.w, self.h
        return (
            max(clip.x, 0),
            max(clip.y, 0),
            min(clip.x + clip.w, self.w),
            min(clip.y + clip.h, self.h),
        )

    def _fix_wide(self, i: int, row: int) -> None:
        """Evita metades órfãs de caracteres largos ao sobrescrever a célula i."""
        chars = self.chars
        if chars[i] == CONT and i > row:
            chars[i - 1] = " "
        elif i + 1 < row + self.w and chars[i + 1] == CONT:
            chars[i + 1] = " "

    def put(self, x: int, y: int, s: str, cs: CellStyle, clip: Rect | None = None) -> int:
        """Escreve `s` a partir de (x, y). Cor None herda o que já está na célula."""
        x0, y0, x1, y1 = self._clip(clip)
        if y < y0 or y >= y1:
            return x
        fg, bg, fl, link = cs
        opaque = fg is not None and bg is not None
        row = y * self.w
        chars, styles = self.chars, self.styles
        last_old = st = cs
        for c, w in clusters(s):
            if x >= x1:
                break
            if x >= x0:
                if x + w > x1:
                    c, w = " ", 1
                i = row + x
                old = styles[i]
                if not opaque and old is not last_old:  # vizinhas costumam ter o mesmo estilo: reaproveita
                    last_old = old
                    st = (fg if fg is not None else old[0], bg if bg is not None else old[1], fl, link)
                self._fix_wide(i, row)
                chars[i] = c
                styles[i] = st
                if w == 2:
                    self._fix_wide(i + 1, row)
                    chars[i + 1] = CONT
                    styles[i + 1] = st
            x += w
        return x

    def fill(self, rect: Rect, ch: str, cs: CellStyle) -> None:
        x0, y0, x1, y1 = self._clip(rect)
        if x0 >= x1 or y0 >= y1:
            return
        n = x1 - x0
        fg, bg, fl, link = cs
        chars, styles = self.chars, self.styles
        opaque = fg is not None and bg is not None
        for y in range(y0, y1):
            row = y * self.w
            a, b = row + x0, row + x1
            if chars[a] == CONT and a > row:
                chars[a - 1] = " "
            if b < row + self.w and chars[b] == CONT:
                chars[b] = " "
            chars[a:b] = [ch] * n
            if opaque:
                styles[a:b] = [cs] * n
                continue
            first = styles[a]
            if styles[a:b].count(first) == n:  # faixa com um estilo só (o comum): uma atribuição
                styles[a:b] = [(fg if fg is not None else first[0], bg if bg is not None else first[1], fl, link)] * n
                continue
            for i in range(a, b):
                old = styles[i]
                styles[i] = (fg if fg is not None else old[0], bg if bg is not None else old[1], fl, link)

    def lines(self) -> list[str]:
        """Texto puro, sem estilos (útil em testes)."""
        out = []
        for y in range(self.h):
            row = self.chars[y * self.w : (y + 1) * self.w]
            out.append("".join(row).rstrip())
        return out


def _switch(prev: CellStyle | None, cur: CellStyle) -> str:
    """SGR do novo estilo, fechando e abrindo o link (OSC 8) quando ele muda."""
    old_link = cell_link(prev) if prev is not None else None
    link = cell_link(cur)
    if link == old_link:
        return sgr(cur)
    close = LINK_CLOSE if old_link else ""
    return close + sgr(cur) + (LINK_OPEN.format(link) if link else "")


def diff(prev: Buffer | None, cur: Buffer) -> str:
    """Sequência ANSI que transforma `prev` em `cur` (frame completo se prev for None)."""
    w = cur.w
    if prev is not None and (prev.w != cur.w or prev.h != cur.h):
        prev = None
    out: list[str] = []
    last_style: CellStyle | None = None
    cx = cy = -1
    cc, cst = cur.chars, cur.styles
    full = prev is None  # sem frame anterior: desenha tudo
    pc = [] if prev is None else prev.chars
    pst = [] if prev is None else prev.styles
    for y in range(cur.h):
        a = y * w
        b = a + w
        if not full and pc[a:b] == cc[a:b] and pst[a:b] == cst[a:b]:
            continue
        x = 0
        while x < w:
            i = a + x
            if cc[i] == CONT:
                x += 1
                continue
            st = cst[i]
            if not full and pc[i] == cc[i] and pst[i] == st:
                x += 1
                continue
            # estende o trecho enquanto as células seguintes mudaram e têm o mesmo estilo:
            # um único "mover + cor + texto" em vez de um por célula
            j = x + 1
            if full:
                while j < w and cst[a + j] == st:
                    j += 1
            else:
                while j < w and cst[a + j] == st and (pc[a + j] != cc[a + j] or pst[a + j] != st):
                    j += 1
            if j < w and cc[a + j] == CONT:  # não corta um caractere largo ao meio
                j += 1
            if cy != y or cx != x:
                out.append(f"\x1b[{y + 1};{x + 1}H")
            if st != last_style:
                out.append(_switch(last_style, st))
                last_style = st
            out.append("".join(cc[i : a + j]))
            x = j
            cx, cy = x, y
    if out:
        if last_style is not None and cell_link(last_style):
            out.append(LINK_CLOSE)
        out.append("\x1b[0m")
    return "".join(out)
