"""Export the asciicast a recording writes (`App(..., record="tour.cast")`) as an animated SVG, or as a GIF.

    from tuitela import cast_to_svg, export_gif

    Path("tour.svg").write_text(cast_to_svg("tour.cast"), encoding="utf-8")   # real text, loops, no dependency
    export_gif("tour.cast", "tour.gif")                                       # runs `agg` when it is on PATH

The SVG replays the cast through the embedded terminal's screen and draws one frame per change, shown for the time
the cast says. A GIF needs a font rasterizer, which the standard library lacks, so `export_gif` hands the cast to
the external `agg` (https://github.com/asciinema/agg) and raises `FileNotFoundError` when it is missing.
The cast is untrusted data: its size, its frames and its screen are bounded, and nothing from it reaches the SVG
unescaped.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from html import escape
from pathlib import Path

from ..core.pty import Pen, TerminalScreen
from .buffer import CONT
from .export import CELL_H, CELL_W, DECORATIONS, FONT, REVERSE_BIT, TEXT_ATTRS, _join
from .style import xterm_rgb
from .theme import current_theme

MAX_CAST_BYTES = 8 * 1024 * 1024
MAX_FRAMES = 2000
MAX_CELLS = 400  # columns and rows of the recorded screen
MERGE_GAP = 0.02  # seconds: writes closer than this make one frame (one terminal read, in effect)
LAST_FRAME_REST = 1.0  # seconds the last frame stays before the loop restarts
CAST_VERSION = 2
GIF_TOOL = "agg"
_UNSAFE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff]")  # not valid in XML text


def _fail(why: str) -> ValueError:
    return ValueError(f"Invalid asciicast: {why}")


def _header(line: str) -> tuple[int, int]:
    try:
        head = json.loads(line)
    except ValueError:
        raise _fail("the first line is not JSON") from None
    if not isinstance(head, dict) or head.get("version") != CAST_VERSION:
        raise _fail(f"only asciicast v{CAST_VERSION} is read")
    size = (head.get("width"), head.get("height"))
    if not all(type(n) is int and 0 < n <= MAX_CELLS for n in size):
        raise _fail(f"width and height must be whole numbers from 1 to {MAX_CELLS}")
    return size  # type: ignore[return-value]


def _event(line: str, last: float) -> tuple[float, str, str]:
    try:
        ev = json.loads(line)
    except ValueError:
        raise _fail(f"an event is not JSON: {line[:40]!r}") from None
    ok = isinstance(ev, list) and len(ev) == 3 and isinstance(ev[1], str)
    if not ok or isinstance(ev[0], bool) or not isinstance(ev[0], (int, float)):
        raise _fail(f"an event is not [time, type, data]: {line[:40]!r}")
    t = float(ev[0])
    if not math.isfinite(t) or t < last:
        raise _fail("event times must be finite and not go back")
    if ev[1] == "o" and not isinstance(ev[2], str):
        raise _fail("the data of an output event must be text")
    return t, ev[1], ev[2] if ev[1] == "o" else ""


def _bound(count: int) -> None:
    if count > MAX_FRAMES:
        raise _fail(f"more than {MAX_FRAMES} frames")


def _screen_color(color, default: str) -> str:
    if color is None:
        return default
    r, g, b = xterm_rgb(color) if isinstance(color, int) else (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return f"#{r:02x}{g:02x}{b:02x}"


def _runs(chars: list[str], pens: list[Pen]):
    x = 0
    while x < len(pens):
        j = x + 1
        while j < len(pens) and pens[j] == pens[x]:
            j += 1
        yield x, j - x, pens[x], "".join(c for c in chars[x:j] if c != CONT)
        x = j


def _text_element(x: int, y: int, fill: str, flags: int, text: str) -> str:
    """One `<text>` for a run of one pen; what the cast wrote is escaped and its control characters are blanks."""
    attrs = [f'fill="{fill}"', *(a for bit, a in TEXT_ATTRS if flags & bit)]
    deco = [d for bit, d in DECORATIONS if flags & bit]
    if deco:
        attrs.append(f'text-decoration="{" ".join(deco)}"')
    return (f'<text x="{x * CELL_W:.1f}" y="{y * CELL_H + CELL_H * 0.75:.1f}" {" ".join(attrs)} '
            f'xml:space="preserve">{escape(_UNSAFE.sub(" ", text))}</text>')


def _frame(screen: TerminalScreen) -> str:
    """The screen as SVG elements: background rects, then one `<text>` per run of one pen."""
    theme = current_theme()
    rects: list[list] = []
    texts: list[str] = []
    for y, (chars, pens) in enumerate(screen.visible()):
        for x, cells, (fg, bg, flags), text in _runs(chars, pens):
            fg_c, bg_c = _screen_color(fg, theme.fg), _screen_color(bg, theme.bg)
            if flags & REVERSE_BIT:
                fg_c, bg_c = bg_c, fg_c
            if bg_c != theme.bg:
                _join(rects, x, y, cells, bg_c)
            if text.strip():
                texts.append(_text_element(x, y, fg_c, flags, text))
    boxes = [f'<rect x="{x * CELL_W:.1f}" y="{y * CELL_H}" width="{n * CELL_W:.1f}" height="{CELL_H}" fill="{c}"/>'
             for x, y, n, c in rects]
    return "".join(boxes) + "".join(texts)


def _frames(lines: list[str], size: tuple[int, int]) -> list[tuple[float, str]]:
    """(start time, SVG) per change of the screen; writes within MERGE_GAP of each other make one."""
    screen = TerminalScreen(*size, scrollback=0)
    pending: list[tuple[float, str]] = []  # (time of the first write of a frame, its data)
    last, last_write = 0.0, -MERGE_GAP
    for line in lines:
        t, kind, data = _event(line, last)
        last = t
        if kind != "o" or not data:
            continue
        if pending and t - last_write <= MERGE_GAP:
            pending[-1] = (pending[-1][0], pending[-1][1] + data)
        else:
            pending.append((t, data))
            _bound(len(pending))
        last_write = t
    if not pending:
        raise _fail("no output events")
    out: list[tuple[float, str]] = []
    for t, data in pending:
        screen.feed(data)
        svg = _frame(screen)
        if not out or svg != out[-1][1]:
            out.append((t, svg))
    return out


def _timed(start: float, end: float, total: float, svg: str) -> str:
    a, b = start / total, end / total
    return (f'<g class="frame" visibility="hidden">{svg}<animate attributeName="visibility" calcMode="discrete" '
            f'values="hidden;visible;hidden" keyTimes="0;{a:.5f};{b:.5f};1" dur="{total:.3f}s" '
            f'repeatCount="indefinite"/></g>')


def svg_from_cast(text: str, *, title: str | None = None) -> str:
    """An animated SVG (it loops) from the text of an asciicast v2: one frame per change of the screen."""
    if len(text) > MAX_CAST_BYTES:
        raise ValueError(f"The asciicast is too large (over {MAX_CAST_BYTES} bytes)")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise _fail("the file is empty")
    cols, rows = _header(lines[0])
    frames = _frames(lines[1:], (cols, rows))
    first = frames[0][0]
    starts = [t - first for t, _ in frames]
    total = starts[-1] + LAST_FRAME_REST
    ends = [*starts[1:], total]
    groups = "".join(_timed(s, e, total, svg) for s, e, (_, svg) in zip(starts, ends, frames, strict=True))
    width, height = cols * CELL_W, rows * CELL_H
    head = f"<title>{escape(title)}</title>" if title else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height}" '
            f'viewBox="0 0 {width:.0f} {height}" font-family="{FONT}" font-size="14">{head}'
            f'<rect width="100%" height="100%" fill="{current_theme().bg}"/>{groups}</svg>')


def cast_to_svg(path: str | Path, *, title: str | None = None) -> str:
    """`svg_from_cast` of a file; a file over MAX_CAST_BYTES is refused without being read whole."""
    with Path(path).open("rb") as f:
        data = f.read(MAX_CAST_BYTES + 1)
    if len(data) > MAX_CAST_BYTES:
        raise ValueError(f"The asciicast is too large (over {MAX_CAST_BYTES} bytes)")
    return svg_from_cast(data.decode("utf-8", errors="replace"), title=title)


def gif_argv(cast: str | Path, out: str | Path, tool: str) -> list[str]:
    """The command that turns a cast into a GIF: an argv list, never a shell string."""
    return [tool, "--", str(cast), str(out)]


def export_gif(cast: str | Path, out: str | Path) -> Path:
    """Write a GIF of the cast with `agg`; `FileNotFoundError` (with how to get it) when `agg` is not on PATH."""
    tool = shutil.which(GIF_TOOL)
    if tool is None:
        raise FileNotFoundError(f"`{GIF_TOOL}` is not on PATH: install it from https://github.com/asciinema/agg "
                                f"or use cast_to_svg, which needs nothing")
    subprocess.run(gif_argv(cast, out, tool), check=True)  # noqa: S603  # argv list, tool found on PATH
    return Path(out)
