"""Drawing: the `Drawing` mixin of `App` builds a frame from the model (the view, the screens below, the toasts,
the tooltip and the selection) and writes it to the terminal: the diff, the overlays, the cursor, the inline
area and the redraws a clock or a blinking cursor ask for."""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from ..layout.overlay import Layers
from ..layout.scope import anchored
from ..layout.stack import Align
from ..render.buffer import Buffer, diff, scroll_diff
from ..render.look import defaults
from ..render.meter import Meter, profiling
from ..render.node import LazySlots, Node, as_node, lazy_slots, render
from ..render.options import ToastPlace
from ..render.record import Recorder
from ..render.style import BOLD, CellStyle, cell_style, color_mode, default_border, default_solid, themed
from ..render.theme import current_theme
from ..widgets.feedback.toast import PLACES, Toasts
from .accessible import Linear
from .cues import Clock, Cues
from .effects import Call, Toast
from .keys import Key
from .routing import Behind
from .selection import MouseSelection, highlight


@dataclass(frozen=True, slots=True)
class _Stale:
    """The frame on screen went out of date by itself (a clock ticked): draw again."""


TOAST_MARGIN = 2  # columns and rows between the toasts and the edges of the screen
CLOCK_SLACK = 0.005  # seconds: a timer can fire a little early; the clock must show the new second
CURSOR_SHAPES = {"block": 1, "underline": 3, "bar": 5}  # DECSCUSR, blinking: the terminal blinks it
CURSOR_BLINK = 0.5  # seconds a drawn cursor stays on, then off (headless); a key shows it again
BLINK_SLACK = 0.01  # the blink timer fires this late, so the frame lands past the change
SHOW_CURSOR, HIDE_CURSOR, RESET_CURSOR_SHAPE = "\x1b[?25h", "\x1b[?25l", "\x1b[0 q"
KITTY_CLEAR = "\x1b_Ga=d,q=2\x1b\\"  # deletes every kitty image placement
KITTY_APC = "\x1b_G"  # how a kitty image payload starts
SUSPEND_KEY = "ctrl+z"
_CUP = re.compile(r"\x1b\[(\d+);(\d+)H")


def _down(n: int) -> str:
    return f"\x1b[{n}B" if n > 0 else ""


def _up(n: int) -> str:
    return f"\x1b[{n}A" if n > 0 else ""


def _cursor_seq(cursor: tuple, shaped: str | None = None) -> str:
    """Move the terminal cursor to `cursor` ((x, y) or (x, y, shape)) and show it. The shape (DECSCUSR) goes
    out only when it differs from `shaped`, the one already set: a terminal may restart its blink on it."""
    x, y, *shape = cursor
    move = f"\x1b[{y + 1};{x + 1}H"
    if not shape:
        return move + SHOW_CURSOR
    if shape[0] not in CURSOR_SHAPES:
        raise ValueError(f"cursor shape must be one of {', '.join(CURSOR_SHAPES)} (got {shape[0]!r})")
    set_shape = "" if shape[0] == shaped else f"\x1b[{CURSOR_SHAPES[shape[0]]} q"
    return move + set_shape + SHOW_CURSOR


def _draw_tip(buf: Buffer, text: str, x: int, y: int) -> None:
    """The button under the pointer lights up (bold, `$primary`), and a one-line tooltip shows under the pointer
    (above it on the last row), kept inside the screen. The same look as hovered icons drawn by apps."""
    target = buf.target_at(x, y)
    for found, rect in buf.regions:
        if found == target and rect.contains(x, y):
            buf.recolor(rect, _lit)
            break
    label = f" {text} "[: buf.w]
    row = y + 1 if y + 1 < buf.h else y - 1
    if row >= 0:
        buf.put(max(0, min(x, buf.w - len(label))), row, label, cell_style("$fg", "$surface", 0))


@themed
@lru_cache(maxsize=256)
def _lit(cs: CellStyle) -> CellStyle:
    return cell_style("$primary", None, BOLD)[0], cs[1], cs[2] | BOLD, cs[3]


def _height_of(node: Node, w: int) -> int:
    """Rows `node` needs at width `w`: the tallest of the layers (screens, dialogs and toasts)."""
    if isinstance(node, Behind):
        return _height_of(node.child, w)
    if isinstance(node, Layers):
        return max((_height_of(c, w) for c in node.children if c is not None), default=0)
    return node.measure(w)[1]


class Drawing:
    """Mixin of `App`. The App provides the model and the view, its options (`background`, `inline`, `suspend`),
    the queue of messages and what `Router` keeps (the screens, the focus, the pointer)."""

    model: Any
    view: Callable
    background: bool
    inline: bool | int
    suspend: bool
    toast_place: ToastPlace
    toast_bar: bool
    _help: bool
    _queue: asyncio.Queue
    _screens: list
    _toasts: tuple[Toast, ...]
    _tip: tuple[str, int, int] | None
    _selection: MouseSelection
    _sync: bool
    _token: object
    _focus: Any
    _views: dict
    _pointer: tuple[int, int] | None
    _recorder: Recorder | None
    _cues: Cues | None
    _clock: Clock
    _waiting: list[asyncio.Future]
    _size: tuple[int, int]

    def _behind(self) -> list:
        raise NotImplementedError

    def _context(self, now: float) -> Any:
        raise NotImplementedError

    def _settle_focus(self, buf: Buffer) -> bool:
        raise NotImplementedError

    def _keys_layer(self) -> Node | None:
        raise NotImplementedError

    def _init_drawing(self, meter: bool) -> None:
        self._last: Buffer | None = None
        self._lazy: LazySlots = {}  # (fn, key) -> (args, node) of the `lazy` calls in this App's frames
        self._drawn: Any = None  # the model the last frame was drawn from
        self._watched: tuple = ()  # rects the last frame asked about through `ctx.hovered`
        self._pointer_read = False  # the last frame read where the mouse is: a mouse move must draw again
        self._refresh: asyncio.TimerHandle | None = None  # pending redraw asked by a clock
        self._cursor: tuple | None = None  # terminal cursor shown after the last frame (None: hidden)
        self._shaped: str | None = None  # the cursor shape set (None: none): reset it on exit
        self._real_cursor = False  # a real terminal shows its own (blinking) cursor: fields draw none
        self._typed = 0.0  # clock of the last key, paste or click: a drawn cursor blinks from it
        self._blink: asyncio.TimerHandle | None = None  # next half-blink of a drawn cursor
        self._overlays: tuple = ()  # raw payloads written after the last frame (kitty images)
        self._linear: Linear | None = None  # accessible mode: plain lines instead of the frame
        self._rows = 0  # inline: rows the area takes on screen
        self._row = 0  # inline: row of the area the terminal cursor is on
        # TUITELA_PROFILE=1 (a summary on exit) or meter=True (a `FrameMeter` on screen): per-frame times
        self._meter: Meter | None = Meter() if meter or profiling() else None
        self._handled = 0  # messages handled since the last frame drawn (for the meter)

    def frame(self, size: tuple[int, int]) -> Buffer:
        """Draw the current model (with screens below, dialog and toasts) into a buffer, without a terminal."""
        now = time.monotonic()
        self._drawn = self.model
        token = lazy_slots.set(self._lazy)  # `lazy` keeps this App's subtrees apart from another App's
        try:
            buf = self._frame(size, now)
            calls = buf.ctx.calls
            if self._settle_focus(buf):  # first frame, or the focused widget went away: draw with the new focus
                buf = self._frame(size, now)
                calls += buf.ctx.calls
        finally:
            lazy_slots.reset(token)
        self._pointer_read = buf.ctx.pointer_read
        self._watched = tuple(buf.ctx.watched)
        for fn, value in calls:  # reported while drawing (a timer ran out): run as messages, after the frame
            self._queue.put_nowait(Call(anchored(fn, self.model), value, self._token))
        return buf

    def _frame(self, size: tuple[int, int], now: float) -> Buffer:
        base = cell_style("$fg", "$bg", 0) if self.background else None
        meter = self._meter
        if meter is not None:
            meter.start()
        node = as_node(self.view(self.model))
        if self._screens:
            node = Layers(*self._behind(), node)
        keys = self._keys_layer()
        if keys is not None:
            node = Layers(node, keys)
        if self._toasts and self._linear is None:  # accessible mode says each toast once instead
            align, valign = PLACES[self.toast_place]
            toasts = Toasts(self._toasts, bar=self.toast_bar)
            node = Layers(node, Align(toasts, align, valign, margin=TOAST_MARGIN))
        if self.inline:
            rows = _height_of(node, size[0]) if self.inline is True else self.inline
            size = (size[0], max(1, min(rows, size[1])))
        if meter is not None:
            meter.lap("view")
        ctx = self._context(now)
        ctx.real_cursor = self._real_cursor
        ctx.meter = self._meter
        ctx.cursor_on = self._sync or int((now - self._typed) / CURSOR_BLINK) % 2 == 0  # the Tester: always on
        buf = render(node, *size, base=base, ctx=ctx)
        if self._tip is not None:
            _draw_tip(buf, *self._tip)
        if self._selection.range is not None:
            highlight(buf, self._selection.range)
        if meter is not None:
            meter.lap("render")
        return buf

    def _screen_state(self) -> tuple:
        """Everything `frame` reads: while it stays equal, the next frame would be identical. The pointer counts only
        when the last frame read it, and a watched rect (a `Tooltip`) counts only whether the pointer is in it: a move
        that enters or leaves none draws nothing."""
        return (self.model, self._toasts, self._selection, self._tip, self.view, current_theme(),
                default_border(), default_solid(), color_mode(), defaults(), self._focus, self._views,
                len(self._screens), self._help, self._pointer if self._pointer_read else None, self._hovering())

    def _hovering(self) -> tuple[bool, ...]:
        pointer = self._pointer
        return tuple(pointer is not None and rect.contains(*pointer) for rect in self._watched)

    def _release_waiting(self) -> None:
        for done in self._waiting:  # the pilot was waiting for this frame
            if not done.done():
                done.set_result(None)
        self._waiting.clear()

    def _draw(self, term, prev: Buffer | None, size: tuple[int, int]) -> Buffer:
        buf = self.frame(size)
        if self._pixels_left(buf):
            prev = None  # sixel and iTerm2 pixels cannot be deleted: writing every cell again covers them
        shown = buf
        if self._linear is not None:
            out = self._linear.frame(prev, buf, self._focus, self._toasts)
        else:
            shown = self._cued(buf)
            out = self._output(prev, shown)
        meter = self._meter
        if meter is not None:
            meter.lap("diff")
        if out:
            # 2026 = synchronized output: the terminal shows the whole frame at once
            term.write("\x1b[?2026h" + out + "\x1b[?2026l")
        if meter is not None:
            meter.lap("write")
            meter.frame(self._handled, len(out.encode()) if out else 0)
        self._handled = 0
        self._last = buf
        self._schedule_refresh(buf.refresh)
        self._schedule_blink(buf.cursor is not None)
        self._release_waiting()
        return shown

    def _cued(self, buf: Buffer) -> Buffer:
        """While a tour records, the frame written out carries its pointer and captions (`cues.py`); the
        terminal shows them too, as the cast is what the terminal gets. `_last` keeps the app alone."""
        cues = self._cues
        return buf if cues is None or self._recorder is None else cues.drawn(buf, self._clock.now())

    def _output(self, prev: Buffer | None, buf: Buffer) -> str:
        """What to write for the full-screen (or inline) frame `buf`, drawn after `prev`."""
        full = prev is None or (prev.w, prev.h) != (buf.w, buf.h)
        # inline, the frame's rows are relative to the prompt: a scroll region would land elsewhere
        out = diff(prev, buf) if self.inline else scroll_diff(prev, buf)
        if out and self._cursor is not None:  # cells written under a visible cursor would make it jump about
            out = HIDE_CURSOR + out
        out += self._after_frame(buf, full, bool(out))
        if out and self._recorder is not None:  # with the cursor: a real terminal draws no cursor cell
            self._recorder.write(out)
        if self.inline:
            out = self._inline(out, buf.h, full)
        return out

    def _pixels_left(self, buf: Buffer) -> bool:
        """True when the last frame drew sixel or iTerm2 pixels that this one does not draw the same way."""
        old = self._overlays
        return bool(old) and tuple(buf.overlays) != old and any(not p.startswith(KITTY_APC) for _, _, p in old)

    def _after_frame(self, buf: Buffer, full: bool, moved: bool) -> str:
        """Overlays (sent again only when they change or after a full redraw) and the terminal cursor."""
        out = []
        overlays = tuple(buf.overlays)
        if overlays != self._overlays or (full and overlays):
            if overlays or self._overlays:
                out.append(KITTY_CLEAR)  # kitty images are deleted; sixel and iTerm2 ones are covered (_pixels_left)
            out += [f"\x1b[{y + 1};{x + 1}H{payload}" for x, y, payload in overlays]
            self._overlays = overlays
        cursor = buf.cursor
        if cursor is not None and (cursor != self._cursor or moved or out):
            out.append(_cursor_seq(cursor, self._shaped))
            self._shaped = cursor[2] if len(cursor) > 2 else self._shaped
        elif cursor is None and self._cursor is not None and not moved:
            out.append(HIDE_CURSOR)  # with cells written, the frame already starts hidden
        self._cursor = cursor
        return "".join(out)

    def _inline(self, out: str, rows: int, full: bool) -> str:
        """Turn the absolute moves of `out` into moves relative to the inline area, which starts at the
        line the cursor was on. A full frame clears the old area and makes room for `rows` lines."""
        pre = ""
        if full:
            # back to the first row, clear it and everything below, then create the rows (scrolling if needed)
            pre = _up(self._row) + "\r\x1b[J" + "\n" * (rows - 1) + _up(rows - 1)
            self._row, self._rows = 0, rows

        def move(m: re.Match) -> str:
            row = int(m[1]) - 1
            step = _down(row - self._row) or _up(self._row - row)
            self._row = row
            return f"{step}\x1b[{m[2]}G"

        return pre + _CUP.sub(move, out)

    def _leave_screen(self, term) -> None:
        """Before the terminal is given back: reset the cursor shape and, inline, leave the last frame in the
        scrollback with the cursor on the line after it."""
        out = RESET_CURSOR_SHAPE if self._shaped else ""
        if self.inline and self._rows:
            out += _down(self._rows - 1 - self._row) + "\r\n"
        if out:
            term.write(out)
        self._shaped, self._cursor, self._overlays, self._rows, self._row = None, None, (), 0, 0

    def _suspended(self, term, msg: Any) -> bool:
        """ctrl+z: hand the terminal to the shell until the process is resumed. True when it happened."""
        if not (self.suspend and isinstance(msg, Key) and msg.name == SUSPEND_KEY):
            return False
        if not getattr(term, "can_suspend", False):
            return False
        self._leave_screen(term)
        term.suspend()
        self._size = term.size()
        return True

    def _schedule_refresh(self, seconds: float | None) -> None:
        """A frame with a clock asks to be redrawn when the time on it changes."""
        if self._refresh is not None:
            self._refresh.cancel()
            self._refresh = None
        if seconds:
            delay = seconds - time.time() % seconds + CLOCK_SLACK  # just after the next second (or minute)
            self._refresh = asyncio.get_running_loop().call_later(delay, self._queue.put_nowait, _Stale())

    def _schedule_blink(self, cursor: bool) -> None:
        """A drawn cursor (no real terminal) is drawn again when it turns on or off."""
        if self._blink is not None:
            self._blink.cancel()
            self._blink = None
        if cursor and not self._real_cursor:
            delay = CURSOR_BLINK - (time.monotonic() - self._typed) % CURSOR_BLINK + BLINK_SLACK
            self._blink = asyncio.get_running_loop().call_later(delay, self._queue.put_nowait, _Stale())
