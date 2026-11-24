"""Export a frame to SVG (for docs, README, screenshots).

    from tuitela.export import to_svg
    open("tuitela.svg", "w").write(to_svg(app.frame((100, 30))))

`App(screenshot_key="f12")` saves an SVG of the current frame when the key is pressed.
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


def to_svg(buf: Buffer, *, title: str | None = None) -> str:
    theme = current_theme()
    fg0, bg0 = theme.fg, theme.bg
    width, height = buf.w * CELL_W, buf.h * CELL_H
    rects: list[str] = []
    texts: list[str] = []
    for y in range(buf.h):
        x = 0
        while x < buf.w:
            i = y * buf.w + x
            style = buf.styles[i]
            run = [buf.chars[i]]
            x2 = x + 1
            while x2 < buf.w and buf.styles[y * buf.w + x2] == style:
                run.append(buf.chars[y * buf.w + x2])
                x2 += 1
            fg_code, bg_code, flags = style[0], style[1], style[2]
            fg, bg = sgr_color(fg_code, fg0), sgr_color(bg_code, bg0)
            if flags & 16:  # reverse
                fg, bg = bg, fg
            if bg != bg0:
                rects.append(f'<rect x="{x * CELL_W:.1f}" y="{y * CELL_H}" width="{(x2 - x) * CELL_W:.1f}" '
                             f'height="{CELL_H}" fill="{bg}"/>')
            text = "".join(c for c in run if c != CONT)
            if text.strip():
                attrs = [f'fill="{fg}"']
                if flags & 1:
                    attrs.append('font-weight="bold"')
                if flags & 4:
                    attrs.append('font-style="italic"')
                if flags & 2:
                    attrs.append('opacity="0.6"')
                deco = [d for bit, d in ((8, "underline"), (32, "line-through")) if flags & bit]
                if deco:
                    attrs.append(f'text-decoration="{" ".join(deco)}"')
                svg_text = (f'<text x="{x * CELL_W:.1f}" y="{y * CELL_H + CELL_H * 0.75:.1f}" '
                            f'{" ".join(attrs)} xml:space="preserve">{escape(text)}</text>')
                link = cell_link(style)
                texts.append(f'<a href="{escape(link)}">{svg_text}</a>' if link else svg_text)
            x = x2
    head = f"<title>{escape(title)}</title>" if title else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height}" '
            f'viewBox="0 0 {width:.0f} {height}" font-family="{FONT}" font-size="14">{head}'
            f'<rect width="100%" height="100%" fill="{bg0}"/>{"".join(rects)}{"".join(texts)}</svg>')
