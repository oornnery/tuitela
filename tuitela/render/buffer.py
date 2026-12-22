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
SCROLL_MIN_ROWS = 4  # rows a shift must explain before `scroll_diff` asks the terminal to scroll
# share of the screen height the moved band must cover before `scroll_diff` scrolls it. Measured on 80x24 to
# 200x60: a Viewport or Log filling the screen (band 22/24, 57/60) sends 2-20x fewer bytes and draws faster; a
# 6- to 20-row table or list (band 6/60 to 20/40) gains little, often loses (zebra stripes rewrite every row
# anyway) and was seen to flicker on every update
SCROLL_MIN_BAND = 2 / 3
SCROLL_PROBES = 4  # changed rows looked up in the previous frame: at 1/4, 2/4 and 3/4 of them
CONTROL_PICTURES, DEL_PICTURE, C1_PICTURE = 0x2400, 0x2421, 0xFFFD  # "␛", "␡" and "�"
# control characters drawn as visible cells: raw, untrusted text could set the title or the clipboard, clear the
# screen or draw fake links (and they take no column, breaking the cell model)
_VISIBLE = {c: CONTROL_PICTURES + c for c in range(0x20)} | {0x7F: DEL_PICTURE} | dict.fromkeys(range(0x80, 0xA0),
                                                                                                C1_PICTURE)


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


@lru_cache(maxsize=4096)
def _over(cs: CellStyle, old: CellStyle) -> CellStyle:
    """`cs` drawn over `old`: a None color inherits. Cached so equal cells share one tuple (the diff compares
    them by identity first)."""
    return cs[0] if cs[0] is not None else old[0], cs[1] if cs[1] is not None else old[1], cs[2], cs[3]


class Buffer:
    __slots__ = ("areas", "base", "chars", "ctx", "cursor", "floats", "h", "over", "overlays", "refresh", "regions",
                 "styles", "w", "widgets")

    def __init__(self, w: int, h: int, base: CellStyle = DEFAULT, ctx: Any = None) -> None:
        self.w = max(0, w)
        self.h = max(0, h)
        n = self.w * self.h
        self.chars: list[str] = [" "] * n
        self.styles: list[CellStyle] = [base] * n
        self.base = base
        # how many layers are under what is being drawn (`Layers`, the content over an effect): a `Box` drawn
        # there is opaque, so it does not take the colors of the layer below
        self.over = 0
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
        # the App's render context (focus, where each state lives, time); None when drawn without an App
        self.ctx = ctx
        # wired widgets in drawing order: (key, node, rect, path); path is where the state lives in the model
        self.widgets: list[tuple[Any, Any, Rect, Any]] = []

    def sub(self, w: int, h: int) -> Buffer:
        """An off-screen buffer that shares the render context; `blit` brings its content back."""
        return Buffer(w, h, ctx=self.ctx)

    def float(self, node: object, rect: Rect) -> None:
        """Schedule `node` to be drawn in `rect` after the tree (it goes on top)."""
        self.floats.append((node, rect))

    def target_at(self, x: int, y: int) -> Hashable | None:
        """id of the node drawn last at position (x, y)."""
        for target, r in reversed(self.regions):
            if r.contains(x, y):
                return target
        return None

    def blit(self, src: Buffer, x: int, y: int, src_y: int, h: int, clip: Rect | None = None) -> None:
        """Copy rows src_y..src_y+h of `src` to (x, y). A None color inherits the destination."""
        if src.refresh is not None:  # a clock inside a scrolled area still asks for its redraw
            self.refresh = src.refresh if self.refresh is None else min(self.refresh, src.refresh)
        x0, y0, x1, y1 = self._clip(clip)
        self._copy_rows(src, x, y, src_y, h, (x0, y0, x1, y1))
        dy0 = y - src_y
        view = Rect(max(x, x0), max(y, y0), min(x + src.w, x1) - max(x, x0), min(y + h, y1) - max(y, y0))
        self._adopt(src, x, dy0, view)

    def _copy_rows(self, src: Buffer, x: int, y: int, src_y: int, h: int, box: tuple[int, int, int, int]) -> None:
        """The cells of `blit`: rows src_y..src_y+h of `src` at (x, y), inside `box` (x0, y0, x1, y1)."""
        x0, y0, x1, y1 = box
        left, right = max(x, x0), min(x + src.w, x1)
        n = right - left
        for row in range(h if n > 0 else 0):
            sy, dy = src_y + row, y + row
            if not (0 <= sy < src.h and y0 <= dy < y1):
                continue
            si, di = sy * src.w + left - x, dy * self.w + left
            self.chars[di : di + n] = src.chars[si : si + n]
            self.styles[di : di + n] = [
                cs if cs[0] is not None and cs[1] is not None else _over(cs, old)
                for cs, old in zip(src.styles[si : si + n], self.styles[di : di + n], strict=True)
            ]

    def _adopt(self, src: Buffer, x: int, dy0: int, view: Rect) -> None:
        """What `src` holds besides cells, moved to where `blit` put it: floats, the cursor, overlays, click
        regions, widgets and selectable areas. `view` is the part of `src` that shows."""
        for node, r in src.floats:  # floats inside a Viewport bubble up to the screen
            self.floats.append((node, Rect(r.x + x, r.y + dy0, r.w, r.h)))
        if src.cursor is not None:
            cx, cy = src.cursor[0] + x, src.cursor[1] + dy0
            if view.contains(cx, cy):
                self.cursor = (cx, cy, *src.cursor[2:])
        for ox, oy, payload in src.overlays:
            # shortcut: an overlay is kept or dropped by its top-left cell, not clipped; enough for images
            if view.contains(ox + x, oy + dy0):
                self.overlays.append((ox + x, oy + dy0, payload))
        first = len(self.regions)
        kept = [first]  # kept[i]: where src.regions[i] would land (for the areas' indices)
        for target, r in src.regions:
            moved = _moved(r, x, dy0, view)
            if moved is not None:
                self.regions.append((target, moved))
            kept.append(len(self.regions))
        for key, node, r, path in src.widgets:  # widgets scrolled out of view stay: tab reaches them
            self.widgets.append((key, node, Rect(r.x + x, r.y + dy0, r.w, r.h), path))
        for r, index in src.areas:
            moved = _moved(r, x, dy0, view)
            if moved is not None:
                self.areas.append((moved, kept[index]))

    def wipe(self, rect: Rect, cs: CellStyle) -> None:
        """Blank the area in `cs` over the buffer's base colors: unlike `fill`, a None color takes nothing from
        the cells it covers (a box in a layer above others)."""
        self.fill(rect, " ", cs)
        x0, y0, x1, y1 = self._clip(rect)
        if x0 >= x1:
            return
        cell = _over(cs, self.base)
        for y in range(y0, y1):
            self.styles[y * self.w + x0 : y * self.w + x1] = [cell] * (x1 - x0)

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
        if not s.isprintable():
            s = s.translate(_VISIBLE)
        if s.isascii():
            return self._put_ascii(x, y, s, cs, x0, x1)
        return self._put_clusters(x, y, s, cs, x0, x1)

    def _put_clusters(self, x: int, y: int, s: str, cs: CellStyle, x0: int, x1: int) -> int:
        """`put` for text with wide or combined characters: cell by cell, a cluster at a time."""
        opaque = cs[0] is not None and cs[1] is not None
        row = y * self.w
        chars, styles = self.chars, self.styles
        last_old = st = cs
        for c, w in clusters(s):
            if x >= x1:
                break
            if x < x0:
                x += w
                continue
            if x + w > x1:
                c, w = " ", 1
            i = row + x
            old = styles[i]
            if not opaque and old is not last_old:  # neighbors usually share the style: reuse it
                last_old = old
                st = _over(cs, old)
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
        fg, bg = cs[0], cs[1]
        if fg is not None and bg is not None:
            styles[i:j] = [cs] * (j - i)
            return end
        last_old = st = cs
        for k in range(i, j):
            old = styles[k]
            if old is not last_old:  # neighbors usually share the style: reuse it
                last_old = old
                st = _over(cs, old)
            styles[k] = st
        return end

    def fill(self, rect: Rect, ch: str, cs: CellStyle, clip: Rect | None = None) -> None:
        """Fill `rect` with `ch`; with `clip`, only the part inside it (a node's own area, like `put`)."""
        x0, y0, x1, y1 = self._clip(rect if clip is None else rect.intersect(clip))
        if x0 >= x1 or y0 >= y1:
            return
        if not ch.isprintable():
            ch = ch.translate(_VISIBLE)
        n = x1 - x0
        fg, bg = cs[0], cs[1]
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
            else:
                self._restyle(a, b, cs)

    def _restyle(self, a: int, b: int, cs: CellStyle) -> None:
        """Draw `cs` over the cells a..b of a row: a None color keeps the one each cell has."""
        styles = self.styles
        first = styles[a]
        if styles[a:b].count(first) == b - a:  # span with a single style (the common case): one assignment
            styles[a:b] = [_over(cs, first)] * (b - a)
            return
        for i in range(a, b):
            styles[i] = _over(cs, styles[i])

    def lines(self) -> list[str]:
        """Plain text, without styles (useful in tests)."""
        out = []
        for y in range(self.h):
            row = self.chars[y * self.w : (y + 1) * self.w]
            out.append("".join(row).rstrip())
        return out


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


def diff(prev: Buffer | None, cur: Buffer, rows: list[int] | None = None) -> str:
    """ANSI sequence that turns `prev` into `cur` (full frame if prev is None). `rows`: the rows known to
    differ, when the caller already compared them."""
    if prev is not None and (prev.w != cur.w or prev.h != cur.h):
        prev = None
    if prev is None:  # no previous frame: draw everything
        pc: list[str] = []
        pst: list[CellStyle] = []
        rows = list(range(cur.h))
    else:
        pc, pst = prev.chars, prev.styles
        if rows is None:
            rows = changed_rows(pc, pst, cur)
    out: list[str] = []
    last_style: CellStyle | None = None
    for y in rows:
        last_style = _diff_row(out, cur, pc, pst, y, last_style, prev is None)
    if out:
        if last_style is not None and cell_link(last_style):
            out.append(LINK_CLOSE)
        out.append("\x1b[0m")
    return "".join(out)


def _diff_row(out: list[str], cur: Buffer, pc: list[str], pst: list[CellStyle], y: int,  # complexipy: ignore
              last_style: CellStyle | None, full: bool) -> CellStyle | None:
    """Append what changed in row `y` to `out`, a run of cells at a time; returns the style the terminal is
    left in. The first run of a row always moves the cursor: the one before ended on another row.

    Kept as one loop: with a function call per run the diff benchmark got slower."""
    w, cc, cst = cur.w, cur.chars, cur.styles
    a = y * w
    x, cx = 0, -1
    while x < w:
        i = a + x
        st = cst[i]
        if cc[i] == CONT or (not full and pc[i] == cc[i] and pst[i] == st):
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
        if cx != x:
            out.append(f"\x1b[{y + 1};{x + 1}H")
        if st != last_style:
            out.append(_switch(last_style, st))
            last_style = st
        out.append("".join(cc[i : a + j]))
        x = cx = j
    return last_style


def changed_rows(pc: list[str], pst: list[CellStyle], cur: Buffer) -> list[int]:
    """Rows of `cur` that differ from the previous chars `pc` and styles `pst` (whole-row slice compares)."""
    w, cc, cst = cur.w, cur.chars, cur.styles
    return [y for y in range(cur.h)
            if pc[y * w:y * w + w] != cc[y * w:y * w + w] or pst[y * w:y * w + w] != cst[y * w:y * w + w]]


def scroll_diff(prev: Buffer | None, cur: Buffer) -> str:
    """`diff`, but when a band of full-width rows moved up or down (a scrolled Viewport), the terminal moves
    them itself (DECSTBM + CSI S/T) and only the rows that are new or still differ are sent. The screen ends up
    the same as with `diff`; anything that is not such a shift is a plain diff. Not for inline mode: the
    scroll region uses absolute rows."""
    if prev is None or (prev.w, prev.h) != (cur.w, cur.h):
        return diff(None, cur)
    rows = changed_rows(prev.chars, prev.styles, cur)
    shift = find_shift(prev, cur, rows)
    if shift is None:
        return diff(prev, cur, rows)
    top, bottom, k = shift
    # SGR reset first: the rows the terminal opens are blank with the current background
    move = f"\x1b[0m\x1b[{top + 1};{bottom}r" + (f"\x1b[{k}S" if k > 0 else f"\x1b[{-k}T") + "\x1b[r"
    return move + diff(shifted(prev, top, bottom, k), cur)


def _nearest_first(y: int, h: int):
    """0..h-1 in order of distance from y (a wheel scroll moves a few rows: found at once)."""
    for d in range(1, h):
        if y - d >= 0:
            yield y - d
        if y + d < h:
            yield y + d


def find_shift(prev: Buffer, cur: Buffer, rows: list[int]) -> tuple[int, int, int] | None:
    """(top, bottom, k): rows top..bottom-1 of `prev` moved up by k (down when k < 0) to make at least
    SCROLL_MIN_ROWS of the changed `rows` of `cur` (by their text), in a band at least SCROLL_MIN_BAND of the
    screen high. None when no shift does."""
    if len(rows) < SCROLL_MIN_ROWS:
        return None
    w, h, pc, cc = cur.w, cur.h, prev.chars, cur.chars
    probes = dict.fromkeys(rows[len(rows) * i // SCROLL_PROBES] for i in range(1, SCROLL_PROBES))
    for y in probes:
        text = cc[y * w:y * w + w]
        if text.count(text[0]) == w:  # a uniform row (blank, a rule) matches anywhere: says nothing
            continue
        # a column where the row changed: a cheap one-cell test before comparing whole rows
        x = next((i for i, (a, b) in enumerate(zip(pc[y * w:y * w + w], text, strict=True)) if a != b), None)
        if x is None:  # only the colors changed: not a moved row
            continue
        c = text[x]
        py = next((p for p in _nearest_first(y, h) if pc[p * w + x] == c and pc[p * w:p * w + w] == text), None)
        if py is None:
            continue
        k = py - y
        moved = [r for r in rows if 0 <= r + k < h and pc[(r + k) * w:(r + k) * w + w] == cc[r * w:r * w + w]]
        shift = _band(moved, k, h)
        if shift is not None:
            return shift
    return None


def _band(moved: list[int], k: int, h: int) -> tuple[int, int, int] | None:
    """(top, bottom, k) for the rows `moved` that came k rows from below (above when k < 0) on a screen h rows
    high; None when they are too few or the band too small to be worth a terminal scroll."""
    if len(moved) < SCROLL_MIN_ROWS:
        return None
    top, bottom = (moved[0], moved[-1] + 1 + k) if k > 0 else (moved[0] + k, moved[-1] + 1)
    return (top, bottom, k) if bottom - top >= h * SCROLL_MIN_BAND else None


def shifted(prev: Buffer, top: int, bottom: int, k: int) -> Buffer:
    """What the terminal shows after scrolling rows top..bottom-1 of `prev` up by k (down if k < 0): the rows
    it opens are blank."""
    out = Buffer(prev.w, prev.h)
    out.chars, out.styles = prev.chars[:], prev.styles[:]
    w, n = prev.w, abs(k)
    a, b = top * w, bottom * w
    blank_chars, blank_styles = [" "] * (n * w), [DEFAULT] * (n * w)
    if k > 0:
        out.chars[a:b] = prev.chars[a + n * w:b] + blank_chars
        out.styles[a:b] = prev.styles[a + n * w:b] + blank_styles
    else:
        out.chars[a:b] = blank_chars + prev.chars[a:b - n * w]
        out.styles[a:b] = blank_styles + prev.styles[a:b - n * w]
    return out
