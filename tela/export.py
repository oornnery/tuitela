"""Exporta um frame para SVG (para documentação, README, screenshots).

    from tela.export import to_svg
    open("tela.svg", "w").write(to_svg(app.frame((100, 30))))

`App(screenshot_key="f12")` salva um SVG do frame atual quando a tecla é apertada.
"""

from __future__ import annotations

from html import escape

from .buffer import CONT, Buffer
from .theme import current_theme

CELL_W, CELL_H = 8.4, 17
FONT = "ui-monospace, 'JetBrains Mono', 'Cascadia Code', Menlo, Consolas, monospace"
_BASE16 = ("#000000", "#cd3131", "#0dbc79", "#e5e510", "#2472c8", "#bc3fbc", "#11a8cd", "#e5e5e5",
           "#666666", "#f14c4c", "#23d18b", "#f5f543", "#3b8eea", "#d670d6", "#29b8db", "#ffffff")


def _xterm(n: int) -> str:
    if n < 16:
        return _BASE16[n]
    if n < 232:
        n -= 16
        steps = (0, 95, 135, 175, 215, 255)
        r, g, b = steps[n // 36], steps[n // 6 % 6], steps[n % 6]
        return f"#{r:02x}{g:02x}{b:02x}"
    v = 8 + (n - 232) * 10
    return f"#{v:02x}{v:02x}{v:02x}"


def sgr_color(code: str | None, default: str) -> str:
    """'38;2;r;g;b' ou '48;5;n' -> '#rrggbb'."""
    if not code:
        return default
    parts = code.split(";")
    if parts[1] == "2":
        r, g, b = (int(v) for v in parts[2:5])
        return f"#{r:02x}{g:02x}{b:02x}"
    return _xterm(int(parts[2]))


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
            fg_code, bg_code, flags = style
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
                texts.append(f'<text x="{x * CELL_W:.1f}" y="{y * CELL_H + CELL_H * 0.75:.1f}" '
                             f'{" ".join(attrs)} xml:space="preserve">{escape(text)}</text>')
            x = x2
    head = f"<title>{escape(title)}</title>" if title else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height}" '
            f'viewBox="0 0 {width:.0f} {height}" font-family="{FONT}" font-size="14">{head}'
            f'<rect width="100%" height="100%" fill="{bg0}"/>{"".join(rects)}{"".join(texts)}</svg>')
