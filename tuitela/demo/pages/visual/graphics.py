"""Graphics: animated Canvas, Plot (line, points and bars), QRCode, Pixels and Image."""

from __future__ import annotations

import math

from .... import Bitmap, Canvas, Col, Field, Image, Input, Model, Pixels, Plot, QRCode, Row, Tabs, Text, Update
from ...page import Page

SECTIONS = ("Canvas", "Plot", "QR Code", "Pixels")
CANVAS_COLS, CANVAS_ROWS = 40, 10
ORBIT = 12  # orbit radius, in braille dots
SPEED = 0.15  # radians per step
STEP = 0.08  # seconds between two steps of the ball
QR_MAX = 40  # characters: the code still fits on the page
WEEK = ("mon", "tue", "wed", "thu", "fri")
SALES = (3, 7, 5, 9, 4)
CURVE = 30
HEART = """\
 rr rr
rrrrrrr
rrrrrrr
 rrrrr
  rrr
   r   """
GRADIENT_SIZE = 8
CHANNEL = 255


def tiny_bitmap() -> Bitmap:
    """An 8x8 gradient made in code: no image file needed."""
    step = CHANNEL // (GRADIENT_SIZE - 1)
    return Bitmap.from_rows([[(x * step, y * step, CHANNEL - x * step) for x in range(GRADIENT_SIZE)]
                             for y in range(GRADIENT_SIZE)])


BITMAP = tiny_bitmap()


class State(Model):
    section: int = 0
    text: Field = Field("https://example.com", max_length=QR_MAX)
    t: int = 0  # steps of the ball on the canvas

    @property
    def on_canvas(self) -> bool:
        return SECTIONS[self.section] == "Canvas"


def canvas(t: int) -> Canvas:
    w, h = CANVAS_COLS * 2, CANVAS_ROWS * 4
    angle = t * SPEED
    x, y = w // 2 + ORBIT * 2 * math.cos(angle), h // 2 + ORBIT * math.sin(angle)
    return (Canvas(CANVAS_COLS, CANVAS_ROWS).rect(0, 0, w, h, "$border")
            .circle(w // 2, h // 2, ORBIT, "$muted").line(w // 2, h // 2, x, y, "$secondary")
            .circle(x, y, 3, "$warning").text(1, 0, f"step {t}", "$muted"))


def plots() -> list:
    xs = [i / 3 for i in range(CURVE)]
    curve = Plot("sine and points", grow=2).line(xs, [math.sin(x) for x in xs], label="sin").scatter(
        xs[::3], [math.cos(x) for x in xs[::3]], color="$warning", label="cos")
    return [Row(curve, Plot("sales", grow=1).bars(SALES, WEEK, color="$success"), gap=2)]


def section(s: State):
    match SECTIONS[s.section]:
        case "Canvas":
            yield canvas(s.t)
            yield Text("each method returns a new Canvas; a timer moves the ball", style="$muted")
        case "Plot":
            yield from plots()
        case "QR Code":
            with Row():
                yield Text("text ", style="$muted")
                yield Input(s.text, grow=1)
            yield QRCode(s.text.value, level="L", quiet_zone=1)
        case _:
            with Row():
                yield Pixels(HEART, {"r": "$error"})
                yield Text("   ")
                yield Image(BITMAP, width=GRADIENT_SIZE)
                yield Text("  Pixels (text + colors) and Image from a Bitmap.from_rows", style="$muted")


def set_section(s: State, index: int) -> State:
    return s.set(section=index)


def view(s: State):
    with Col(gap=1):
        yield Tabs(SECTIONS, s.section, on_change=set_section)
        yield from section(s)


update = Update()


@update.every(STEP, when="on_canvas")
def move_ball(s: State) -> State:
    return s.set(t=s.t + 1)


PAGE = Page("Graphics", "Visual", "Canvas, Plot, QRCode, Pixels and Image", view, '''
Canvas(40, 10).circle(40, 20, 12, "$muted").line(0, 0, 79, 39, "$primary")
Plot().line(xs, ys, label="sin").scatter(xs, zs)   Plot().bars(values, names)
QRCode(m.text.value)    Pixels("#.#", {"#": "$error", ".": None})   Image(bmp)
Image("photo.png", protocol="auto")    # kitty, iTerm2 or sixel pixels, else blocks
''', State(), update)
