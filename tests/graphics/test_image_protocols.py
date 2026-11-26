"""Images in sixel and iTerm2: payloads built from the decoded pixels, and the terminal detection of "auto"."""

import base64
import re

import pytest

from tuitela.graphics.image import Bitmap, Image, decode_png, image_protocol
from tuitela.graphics.pixels import encode_png, iterm2_escape, sixel_escape
from tuitela.render.node import render

RED, BLUE = (255, 0, 0), (0, 0, 255)
FLAG = Bitmap.from_rows([[RED, RED, BLUE], [RED, BLUE, BLUE], [BLUE, BLUE, BLUE],
                         [RED, RED, RED], [BLUE, RED, BLUE], [RED, BLUE, RED], [BLUE, BLUE, BLUE]])
_SIXEL = re.compile(r"\x1bP0;1;0q\"1;1;(\d+);(\d+)(.*)\x1b\\", re.DOTALL)
_COLOR = re.compile(r"#(\d+);2;(\d+);(\d+);(\d+)")
_TOKEN = re.compile(r"#(\d+)|!(\d+)(.)|([?-~])|(\$)|(-)")
DETECTED = ("KITTY_WINDOW_ID", "TERM", "TERM_PROGRAM", "WT_SESSION")


def byte(percent: str) -> int:
    return round(int(percent) * 255 / 100)


def decode_sixel(payload: str) -> list[list[tuple[int, int, int]]]:
    """The pixels a terminal would draw from `payload` (a test decoder: colors, repeats, $ and -)."""
    m = _SIXEL.fullmatch(payload)
    assert m is not None
    width, height, body = int(m[1]), int(m[2]), m[3]
    colors = {int(c[1]): (byte(c[2]), byte(c[3]), byte(c[4])) for c in _COLOR.finditer(body)}
    body = _COLOR.sub(lambda c: f"#{c[1]}", body)
    rows = [[(0, 0, 0)] * width for _ in range(height)]
    color = x = band = 0
    for t in _TOKEN.finditer(body):
        if t[1]:
            color = int(t[1])
        elif t[5]:
            x = 0
        elif t[6]:
            x, band = 0, band + 6
        else:
            count, char = (int(t[2]), t[3]) if t[2] else (1, t[4])
            paint(rows, colors[color], (x, band, count), ord(char) - 63)
            x += count
    return rows


def paint(rows: list[list[tuple[int, int, int]]], color: tuple[int, int, int], at: tuple[int, int, int],
          bits: int) -> None:
    """Set the pixels of `count` equal sixels at (x, band)."""
    x, band, count = at
    for bit in range(6):
        if bits >> bit & 1 and band + bit < len(rows):
            rows[band + bit][x : x + count] = [color] * count


def test_png_encoding_round_trips_through_the_decoder():
    assert decode_png(encode_png(FLAG)) == FLAG


def test_sixel_draws_the_pixels_with_a_small_palette():
    rows = decode_sixel(sixel_escape(FLAG, (0, 0, 0)))
    assert rows == [[FLAG.pixel(x, y)[:3] for x in range(FLAG.width)] for y in range(FLAG.height)]


def test_sixel_blends_transparent_pixels_with_the_background():
    clear = Bitmap.from_rows([[(255, 0, 0, 0), (255, 0, 0, 255)]])
    assert decode_sixel(sixel_escape(clear, (0, 0, 255))) == [[BLUE, RED]]


def test_sixel_payload_has_no_control_character_but_its_frame():
    body = sixel_escape(FLAG, (0, 0, 0))[2:-2]
    assert not any(ord(c) < 32 or ord(c) == 127 for c in body)


def test_iterm2_sends_a_png_sized_in_cells():
    out = iterm2_escape(FLAG, 4, 2)
    m = re.fullmatch(r"\x1b\]1337;File=inline=1;size=(\d+);width=4;height=2;preserveAspectRatio=1;"
                     r"doNotMoveCursor=1:([A-Za-z0-9+/=]+)\x07", out)
    assert m is not None
    png = base64.b64decode(m[2])
    assert int(m[1]) == len(png) and decode_png(png) == FLAG


@pytest.mark.parametrize("protocol", ["sixel", "iterm2"])
def test_pixel_protocols_reserve_the_cells_and_register_one_overlay(protocol):
    buf = render(Image(FLAG, protocol=protocol), 10, 5)
    [(x, y, payload)] = buf.overlays
    assert (x, y) == (0, 0) and payload.startswith("\x1bP" if protocol == "sixel" else "\x1b]1337;")
    assert buf.chars[:3] == [" "] * 3


@pytest.mark.parametrize(("env", "protocol"), [
    ({}, "blocks"),
    ({"TERM": "foot"}, "sixel"),
    ({"TERM": "mlterm"}, "sixel"),
    ({"TERM_PROGRAM": "iTerm.app"}, "iterm2"),
    ({"TERM_PROGRAM": "iTerm.app", "KITTY_WINDOW_ID": "1"}, "kitty"),
    ({"TERM_PROGRAM": "WezTerm"}, "kitty"),
    ({"WT_SESSION": "0f8e6c1a-5b2d-4c3e-9a7f-1d2e3f4a5b6c"}, "sixel"),  # Windows Terminal (also from WSL)
    ({"WT_SESSION": "1", "TERM_PROGRAM": "WezTerm"}, "kitty"),  # a terminal started from Windows Terminal
    ({"WT_SESSION": "1", "TERM_PROGRAM": "mintty"}, "iterm2"),
])
def test_auto_picks_the_best_protocol_the_terminal_announces(monkeypatch, env, protocol):
    for name in DETECTED:
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert image_protocol("auto") == protocol
    assert image_protocol("blocks") == "blocks"


class _Screen:
    def __init__(self) -> None:
        self.out: list[str] = []

    def write(self, data: str) -> None:
        self.out.append(data)


def test_sixel_pixels_that_go_away_are_covered_by_every_cell_again():
    from tuitela import App, Col, Model, Text, Update

    class Shown(Model):
        picture: bool = True

    update = Update()

    @update.key("x")
    def hide(m: Shown) -> Shown:
        return m.set(picture=False)

    bmp = Bitmap.from_rows([[(255, 0, 0)] * 4] * 4)

    def view(m: Shown):
        return Col(Text("top"), Image(bmp, protocol="sixel")) if m.picture else Col(Text("top"))

    app, term, size = App(Shown(), update, view), _Screen(), (20, 4)
    first = app._draw(term, None, size)
    app.model = app.model.set(picture=False)
    term.out.clear()
    app._draw(term, first, size)
    written = "".join(term.out)
    assert "\x1b[2;1H" in written  # the rows under the picture are written again, though their cells did not change
