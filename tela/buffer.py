"""Buffer de células e diff entre frames.

O buffer é plano (duas listas) para que comparar linhas inteiras seja uma
comparação de fatias, feita em C. Só as células alteradas viram saída ANSI.
"""

from __future__ import annotations

from collections.abc import Hashable

from .geometry import Rect
from .style import DIM, CellStyle, sgr
from .text import clusters


DEFAULT: CellStyle = (None, None, 0)
CONT = ""  # segunda metade de um caractere largo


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
        self.floats: list[tuple[object, Rect]] = []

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
                fg, bg, fl = src.styles[si]
                old = self.styles[di]
                self.chars[di] = src.chars[si]
                self.styles[di] = (fg if fg is not None else old[0], bg if bg is not None else old[1], fl)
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

    def dim(self, rect: Rect) -> None:
        """Escurece uma área (fundo de modal)."""
        x0, y0, x1, y1 = self._clip(rect)
        styles = self.styles
        for yy in range(y0, y1):
            for i in range(yy * self.w + x0, yy * self.w + x1):
                fg, bg, fl = styles[i]
                styles[i] = (fg, bg, fl | DIM)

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
        fg, bg, fl = cs
        row = y * self.w
        chars, styles = self.chars, self.styles
        for c, w in clusters(s):
            if x >= x1:
                break
            if x >= x0:
                if x + w > x1:
                    c, w = " ", 1
                i = row + x
                old = styles[i]
                st = (fg if fg is not None else old[0], bg if bg is not None else old[1], fl)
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
        fg, bg, fl = cs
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
                styles[a:b] = [(fg if fg is not None else first[0], bg if bg is not None else first[1], fl)] * n
                continue
            for i in range(a, b):
                old = styles[i]
                styles[i] = (fg if fg is not None else old[0], bg if bg is not None else old[1], fl)

    def lines(self) -> list[str]:
        """Texto puro, sem estilos (útil em testes)."""
        out = []
        for y in range(self.h):
            row = self.chars[y * self.w : (y + 1) * self.w]
            out.append("".join(row).rstrip())
        return out


def diff(prev: Buffer | None, cur: Buffer) -> str:
    """Sequência ANSI que transforma `prev` em `cur` (frame completo se prev for None)."""
    w = cur.w
    if prev is not None and (prev.w != cur.w or prev.h != cur.h):
        prev = None
    out: list[str] = []
    last_style: CellStyle | None = None
    cx = cy = -1
    cc, cst = cur.chars, cur.styles
    pc = prev.chars if prev else None
    pst = prev.styles if prev else None
    for y in range(cur.h):
        a = y * w
        b = a + w
        if pc is not None and pc[a:b] == cc[a:b] and pst[a:b] == cst[a:b]:  # type: ignore[index]
            continue
        x = 0
        while x < w:
            i = a + x
            if cc[i] == CONT:
                x += 1
                continue
            st = cst[i]
            if pc is not None and pc[i] == cc[i] and pst[i] == st:  # type: ignore[index]
                x += 1
                continue
            # estende o trecho enquanto as células seguintes mudaram e têm o mesmo estilo:
            # um único "mover + cor + texto" em vez de um por célula
            j = x + 1
            if pc is None:
                while j < w and cst[a + j] == st:
                    j += 1
            else:
                while j < w and cst[a + j] == st and (pc[a + j] != cc[a + j] or pst[a + j] != st):  # type: ignore[index]
                    j += 1
            if j < w and cc[a + j] == CONT:  # não corta um caractere largo ao meio
                j += 1
            if cy != y or cx != x:
                out.append(f"\x1b[{y + 1};{x + 1}H")
            if st != last_style:
                out.append(sgr(st))
                last_style = st
            out.append("".join(cc[i : a + j]))
            x = j
            cx, cy = x, y
    if out:
        out.append("\x1b[0m")
    return "".join(out)
