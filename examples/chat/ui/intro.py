"""Opening animation: the logo appears pixel by pixel, in the theme colors."""

from __future__ import annotations

from tela import Pixels, Rain, Reveal, Text, center, col, layers

from .config import INTRO_REVEAL

GLYPHS = {
    "t": ("#####", "..#..", "..#..", "..#..", "..#.."),
    "e": ("#####", "#....", "####.", "#....", "#####"),
    "l": ("#....", "#....", "#....", "#....", "#####"),
    "a": (".###.", "#...#", "#####", "#...#", "#...#"),
}
WORD = "tela"
SCALE = 3  # screen pixels per glyph pixel
LETTER_GAP = 1  # glyph pixels between letters
COLORS = ("$primary", "$secondary", "$success", "$warning")  # one per letter
SUBTITLE = "chat · your terminal assistant"
SUBTITLE_AFTER = 8  # frames before the subtitle starts to decode
RAIN_DENSITY = 0.25  # light, so the logo stays readable
SCATTER = 7919  # prime that spreads the order in which pixels appear


def logo() -> list[list[int | None]]:
    """The word as a grid: the letter index where a pixel is on, None where it is off."""
    rows: list[list[int | None]] = []
    for y in range(len(GLYPHS[WORD[0]])):
        line: list[int | None] = []
        for i, letter in enumerate(WORD):
            line += [i if ch == "#" else None for ch in GLYPHS[letter][y]] + [None] * LETTER_GAP
        scaled = [cell for cell in line[:-LETTER_GAP] for _ in range(SCALE)]
        rows += [scaled] * SCALE
    return rows


LOGO = logo()


def appears_at(x: int, y: int) -> int:
    """Frame in which the pixel (x, y) turns on: scattered, but always the same order."""
    return (x * SCATTER + y * SCATTER * 3 + x * y) % INTRO_REVEAL


def intro_view(frame: int):
    """The logo appears pixel by pixel over falling rain, and the subtitle decodes itself."""
    grid = [[COLORS[cell] if cell is not None and appears_at(x, y) <= frame else None for x, cell in enumerate(row)]
            for y, row in enumerate(LOGO)]
    subtitle = Reveal(SUBTITLE, max(0, frame - SUBTITLE_AFTER), decode=True, cursor=False, style="bold $primary")
    hint = Text("press any key to skip", style="$muted", align="center")
    title = col(Pixels(grid), Text(""), center(subtitle), Text(""), hint)
    return layers(Rain(frame, color="$primary", density=RAIN_DENSITY), center(title, grow=1))
