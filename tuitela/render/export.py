"""Export a frame to SVG (for docs, README, screenshots).

    from tuitela.export import to_svg
    open("tuitela.svg", "w", encoding="utf-8").write(to_svg(app.frame((100, 30))))

`App(keys=AppKeys(screenshot="f12"))` saves an SVG of the current frame when the key is pressed.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

from .buffer import CONT, Buffer, diff
from .style import ansi16_index, cell_link, xterm_rgb
from .theme import current_theme

CELL_W, CELL_H = 8.4, 17
FONT = "ui-monospace, 'JetBrains Mono', 'Cascadia Code', Menlo, Consolas, monospace"


def sgr_color(code: str | None, default: str) -> str:
    """'38;2;r;g;b', '48;5;n' or '91' (16 colors) -> '#rrggbb'."""
    if not code:
        return default
    parts = code.split(";")
    if len(parts) == 1:
        r, g, b = xterm_rgb(ansi16_index(code))
    elif parts[1] == "2":
        r, g, b = (int(v) for v in parts[2:5])
    else:
        r, g, b = xterm_rgb(int(parts[2]))
    return f"#{r:02x}{g:02x}{b:02x}"


def to_text(buf: Buffer) -> str:
    """The frame as plain text, without colors."""
    return "\n".join(buf.lines()) + "\n"


def to_ansi(buf: Buffer) -> str:
    """The frame with its ANSI color sequences: `cat` the file in a terminal to see it."""
    return diff(None, buf) + "\x1b[0m\n"


def save_frame(buf: Buffer, path: str | Path) -> Path:
    """Save the frame; the format comes from the suffix: .svg, .ans (ANSI) or anything else as plain text."""
    path = Path(path)
    writers = {".svg": to_svg, ".ans": to_ansi, ".ansi": to_ansi}
    path.write_text(writers.get(path.suffix.lower(), to_text)(buf), encoding="utf-8")
    return path


# (flag bit, the SVG attribute it becomes): bold, italic and dim, in the order they are written
TEXT_ATTRS = ((1, 'font-weight="bold"'), (4, 'font-style="italic"'), (2, 'opacity="0.6"'))
DECORATIONS = ((8, "underline"), (32, "line-through"))
REVERSE_BIT = 16


def _style_runs(buf: Buffer):
    """Each stretch of a row drawn in one style: (x, y, cells, style, characters)."""
    for y in range(buf.h):
        row, x = y * buf.w, 0
        while x < buf.w:
            style = buf.styles[row + x]
            x2 = x + 1
            while x2 < buf.w and buf.styles[row + x2] == style:
                x2 += 1
            yield x, y, x2 - x, style, buf.chars[row + x : row + x2]
            x = x2


def _svg_text(x: int, y: int, text: str, fg: str, style) -> str:
    """The `<text>` of a run (inside an `<a>` when the style carries a link)."""
    flags = style[2]
    attrs = [f'fill="{fg}"', *(attr for bit, attr in TEXT_ATTRS if flags & bit)]
    deco = [d for bit, d in DECORATIONS if flags & bit]
    if deco:
        attrs.append(f'text-decoration="{" ".join(deco)}"')
    svg_text = (f'<text x="{x * CELL_W:.1f}" y="{y * CELL_H + CELL_H * 0.75:.1f}" '
                f'{" ".join(attrs)} xml:space="preserve">{escape(text)}</text>')
    link = cell_link(style)
    return f'<a href="{escape(link)}">{svg_text}</a>' if link else svg_text


def _join(spans: list[list], x: int, y: int, cells: int, bg: str) -> None:
    """Add a run of background `bg`, joined to the run before it when they touch: one rect, because the seam
    between two would show as a thin line once the SVG is drawn."""
    last = spans[-1] if spans else None
    if last is not None and last[1] == y and last[0] + last[2] == x and last[3] == bg:
        last[2] += cells
    else:
        spans.append([x, y, cells, bg])


def to_svg(buf: Buffer, *, title: str | None = None) -> str:
    theme = current_theme()
    fg0, bg0 = theme.fg, theme.bg
    width, height = buf.w * CELL_W, buf.h * CELL_H
    spans: list[list] = []  # [x, y, cells, color]: runs of one background, joined across styles
    texts: list[str] = []
    for x, y, cells, style, run in _style_runs(buf):
        fg, bg = sgr_color(style[0], fg0), sgr_color(style[1], bg0)
        if style[2] & REVERSE_BIT:
            fg, bg = bg, fg
        if bg != bg0:
            _join(spans, x, y, cells, bg)
        text = "".join(c for c in run if c != CONT)
        if text.strip():
            texts.append(_svg_text(x, y, text, fg, style))
    rects = [f'<rect x="{x * CELL_W:.1f}" y="{y * CELL_H}" width="{cells * CELL_W:.1f}" height="{CELL_H}" '
             f'fill="{bg}"/>' for x, y, cells, bg in spans]
    head = f"<title>{escape(title)}</title>" if title else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height}" '
            f'viewBox="0 0 {width:.0f} {height}" font-family="{FONT}" font-size="14">{head}'
            f'<rect width="100%" height="100%" fill="{bg0}"/><g shape-rendering="crispEdges">{"".join(rects)}</g>'
            f'{"".join(texts)}</svg>')
