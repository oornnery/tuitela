"""Cell buffer and diff between frames.

The buffer is flat (two lists) so that comparing whole rows is a
slice comparison, done in C. Only changed cells become ANSI output.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from functools import lru_cache
from typing import Any

from .geometry import Rect
from .style import DIM, CellStyle, cell_link, sgr
from .text import clusters

Amount = float  # inside Buffer, `float` is the method that schedules floats

DEFAULT: CellStyle = (None, None, 0, None)
CONT = ""  # second half of a wide character
SHADE = 0.5  # how much `shade` darkens by default (0 nothing, 1 black)
SHADOW = 0.6  # shadow of modals and dropdowns
LINK_OPEN, LINK_CLOSE = "\x1b]8;;{}\x1b\\", "\x1b]8;;\x1b\\"


def mix_sgr(code: str | None, rgb: tuple[int, int, int], t: float) -> str | None:
    """Blend a truecolor SGR color ('38;2;r;g;b') with `rgb`. Return None if it is not truecolor."""
    if code is None or code[2:5] != ";2;":
        return None
    parts = code.split(";")
    mixed = (round(int(v) + (target - int(v)) * t) for v, target in zip(parts[2:5], rgb, strict=True))
    return ";".join((parts[0], "2", *map(str, mixed)))


@lru_cache(maxsize=4096)
def shade_cell(cs: CellStyle, amount: float) -> CellStyle:
    """Cell darkened toward black; without a truecolor foreground, it gets DIM."""
    fg, bg, fl, link = cs
    new_fg, new_bg = mix_sgr(fg, (0, 0, 0), amount), mix_sgr(bg, (0, 0, 0), amount)
    return new_fg or fg, new_bg or bg, fl if new_fg else fl | DIM, link


class Buffer:
    __slots__ = ("areas", "chars", "cursor", "floats", "h", "overlays", "refresh", "regions", "styles", "w")

    def __init__(self, w: int, h: int, base: CellStyle = DEFAULT) -> None:
        self.w = max(0, w)
        self.h = max(0, h)
        n = self.w * self.h
        self.chars: list[str] = [" "] * n
        self.styles: list[CellStyle] = [base] * n
        # areas of nodes with an `id`, in drawing order (the last one is on top)
        self.regions: list[tuple[Hashable, Rect]] = []
        # text areas of `selectable` nodes, in drawing order, each with len(regions) when it was registered:
        # click targets after that index were drawn inside the area
        self.areas: list[tuple[Rect, int]] = []
        # floating nodes (dropdowns, tooltips): drawn after the tree, above everything
        self.floats: list[tuple[Any, Rect]] = []
        # seconds until this frame goes stale by itself (a clock sets it); None: only messages change it
        self.refresh: float | None = None
        # where the terminal cursor shows after the frame: (x, y) or (x, y, shape), shape "block", "bar" or
        # "underline"; None hides it. A text field sets it while rendering
        self.cursor: tuple | None = None
        # raw escape sequences written after the frame with the cursor at (x, y): (x, y, payload), e.g. kitty images
        self.overlays: list[tuple[int, int, str]] = []

    def float(self, node: object, rect: Rect) -> None:
        """Schedule `node` to be drawn in `rect` after the tree (it goes on top)."""
        self.floats.append((node, rect))

    def target_at(self, x: int, y: int) -> Hashable | None:
        """id of the node drawn last at position (x, y)."""
        for target, r in reversed(self.regions):
            if r.x <= x < r.x + r.w and r.y <= y < r.y + r.h:
                return target
        return None

    def blit(self, src: Buffer, x: int, y: int, src_y: int, h: int, clip: Rect | None = None) -> None:
        """Copy rows src_y..src_y+h of `src` to (x, y). A None color inherits the destination."""
        if src.refresh is not None:  # a clock inside a scrolled area still asks for its redraw
            self.refresh = src.refresh if self.refresh is None else min(self.refresh, src.refresh)
        x0, y0, x1, y1 = self._clip(clip)
        left, right = max(x, x0), min(x + src.w, x1)
        n = right - left
        for r in range(h if n > 0 else 0):
            sy, dy = src_y + r, y + r
            if not (0 <= sy < src.h and y0 <= dy < y1):
                continue
            si, di = sy * src.w + left - x, dy * self.w + left
            self.chars[di : di + n] = src.chars[si : si + n]
            self.styles[di : di + n] = [
                cs if cs[0] is not None and cs[1] is not None
                else (cs[0] if cs[0] is not None else old[0], cs[1] if cs[1] is not None else old[1], cs[2], cs[3])
                for cs, old in zip(src.styles[si : si + n], self.styles[di : di + n], strict=True)
            ]
        dy0 = y - src_y
        view = Rect(max(x, x0), max(y, y0), min(x + src.w, x1) - max(x, x0), min(y + h, y1) - max(y, y0))
        for node, r in src.floats:  # floats inside a Viewport bubble up to the screen
            self.floats.append((node, Rect(r.x + x, r.y + dy0, r.w, r.h)))
        if src.cursor is not None:
            cx, cy = src.cursor[0] + x, src.cursor[1] + dy0
            if _inside(cx, cy, view):
                self.cursor = (cx, cy, *src.cursor[2:])
        for ox, oy, payload in src.overlays:
            # shortcut: an overlay is kept or dropped by its top-left cell, not clipped; enough for images
            if _inside(ox + x, oy + dy0, view):
                self.overlays.append((ox + x, oy + dy0, payload))
        first = len(self.regions)
        kept = [first]  # kept[i]: where src.regions[i] would land (for the areas' indices)
        for target, r in src.regions:
            moved = _moved(r, x, dy0, view)
            if moved is not None:
                self.regions.append((target, moved))
            kept.append(len(self.regions))
        for r, index in src.areas:
            moved = _moved(r, x, dy0, view)
            if moved is not None:
                self.areas.append((moved, kept[index]))

    def recolor(self, rect: Rect, fn: Callable[[CellStyle], CellStyle]) -> None:
        """Replace the style of each cell in the area with `fn(style)` (use a cached `fn`)."""
        x0, y0, x1, y1 = self._clip(rect)
        styles = self.styles
        for yy in range(y0, y1):
            a, b = yy * self.w + x0, yy * self.w + x1
            styles[a:b] = map(fn, styles[a:b])

    def shade(self, rect: Rect, amount: Amount = SHADE) -> None:
        """Darken an area by blending truecolor colors with black; the others get DIM."""
        self.recolor(rect, lambda cs: shade_cell(cs, amount))

    def shadow(self, rect: Rect, amount: Amount = SHADOW) -> None:
        """Shadow of a float in `rect`: one column to the right and one row below."""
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
        """Avoid orphan halves of wide characters when overwriting cell i."""
        chars = self.chars
        if chars[i] == CONT and i > row:
            chars[i - 1] = " "
        elif i + 1 < row + self.w and chars[i + 1] == CONT:
            chars[i + 1] = " "

    def put(self, x: int, y: int, s: str, cs: CellStyle, clip: Rect | None = None) -> int:
        """Write `s` starting at (x, y). A None color inherits what is already in the cell."""
        x0, y0, x1, y1 = self._clip(clip)
        if y < y0 or y >= y1:
            return x
        if s.isascii():
            return self._put_ascii(x, y, s, cs, x0, x1)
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
                if not opaque and old is not last_old:  # neighbors usually share the style: reuse it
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

    def _put_ascii(self, x: int, y: int, s: str, cs: CellStyle, x0: int, x1: int) -> int:
        """`put` for one-column characters: whole slices instead of cell by cell (same result)."""
        end = x + len(s) if x + len(s) <= x1 else max(x, x1)  # where the cell-by-cell loop stops
        a, b = max(x, x0), min(x + len(s), x1)
        if a >= b:
            return end
        row = y * self.w
        i, j = row + a, row + b
        chars, styles = self.chars, self.styles
        if chars[i] == CONT and i > row:  # do not leave half of a wide character behind
            chars[i - 1] = " "
        if j < row + self.w and chars[j] == CONT:
            chars[j] = " "
        chars[i:j] = s[a - x : b - x]
        fg, bg, fl, link = cs
        if fg is not None and bg is not None:
            styles[i:j] = [cs] * (j - i)
            return end
        last_old = st = cs
        for k in range(i, j):
            old = styles[k]
            if old is not last_old:  # neighbors usually share the style: reuse it
                last_old = old
                st = (fg if fg is not None else old[0], bg if bg is not None else old[1], fl, link)
            styles[k] = st
        return end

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
            if styles[a:b].count(first) == n:  # span with a single style (the common case): one assignment
                styles[a:b] = [(fg if fg is not None else first[0], bg if bg is not None else first[1], fl, link)] * n
                continue
            for i in range(a, b):
                old = styles[i]
                styles[i] = (fg if fg is not None else old[0], bg if bg is not None else old[1], fl, link)

    def lines(self) -> list[str]:
        """Plain text, without styles (useful in tests)."""
        out = []
        for y in range(self.h):
            row = self.chars[y * self.w : (y + 1) * self.w]
            out.append("".join(row).rstrip())
        return out


def _inside(x: int, y: int, view: Rect) -> bool:
    return view.x <= x < view.x + view.w and view.y <= y < view.y + view.h


def _moved(r: Rect, dx: int, dy: int, view: Rect) -> Rect | None:
    """`r` shifted by (dx, dy) and clipped to `view`; None when nothing of it shows."""
    x, y = r.x + dx, r.y + dy
    top, bottom = max(y, view.y), min(y + r.h, view.y + view.h)
    left, right = max(x, view.x), min(x + r.w, view.x + view.w)
    if top < bottom and left < right:
        return Rect(left, top, right - left, bottom - top)
    return None


def _switch(prev: CellStyle | None, cur: CellStyle) -> str:
    """SGR of the new style, closing and opening the link (OSC 8) when it changes."""
    old_link = cell_link(prev) if prev is not None else None
    link = cell_link(cur)
    if link == old_link:
        return sgr(cur)
    close = LINK_CLOSE if old_link else ""
    return close + sgr(cur) + (LINK_OPEN.format(link) if link else "")


def diff(prev: Buffer | None, cur: Buffer) -> str:
    """ANSI sequence that turns `prev` into `cur` (full frame if prev is None)."""
    w = cur.w
    if prev is not None and (prev.w != cur.w or prev.h != cur.h):
        prev = None
    out: list[str] = []
    last_style: CellStyle | None = None
    cx = cy = -1
    cc, cst = cur.chars, cur.styles
    full = prev is None  # no previous frame: draw everything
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
            # extend the run while the following cells changed and share the style:
            # a single "move + color + text" instead of one per cell
            j = x + 1
            if full:
                while j < w and cst[a + j] == st:
                    j += 1
            else:
                while j < w and cst[a + j] == st and (pc[a + j] != cc[a + j] or pst[a + j] != st):
                    j += 1
            if j < w and cc[a + j] == CONT:  # do not split a wide character in half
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
