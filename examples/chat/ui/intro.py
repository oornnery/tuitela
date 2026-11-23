"""Opening animation: the logo appears pixel by pixel, in the theme colors."""

from __future__ import annotations

from tela import Pixels, Text, center, col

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
    grid = [[COLORS[cell] if cell is not None and appears_at(x, y) <= frame else None for x, cell in enumerate(row)]
            for y, row in enumerate(LOGO)]
    hint = Text("press any key to skip", style="$muted", align="center")
    return center(col(Pixels(grid), Text(""), Text("chat", style="bold $muted", align="center"), hint), grow=1)
