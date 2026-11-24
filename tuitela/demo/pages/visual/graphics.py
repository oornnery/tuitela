"""Graphics: animated Canvas, Plot (line, points and bars), QRCode, Pixels and Image."""

from __future__ import annotations

import math

from .... import (
    Bitmap,
    Canvas,
    Click,
    Field,
    Image,
    Input,
    Model,
    Pixels,
    Plot,
    QRCode,
    Tabs,
    Text,
    Update,
    col,
    row,
)
from ...page import Ctx, Page

SECTIONS = ("Canvas", "Plot", "QR Code", "Pixels")
CANVAS_COLS, CANVAS_ROWS = 40, 10
ORBIT = 12  # orbit radius, in braille dots
SPEED = 0.15  # radians per frame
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


def canvas(frame: int) -> Canvas:
    w, h = CANVAS_COLS * 2, CANVAS_ROWS * 4
    angle = frame * SPEED
    x, y = w // 2 + ORBIT * 2 * math.cos(angle), h // 2 + ORBIT * math.sin(angle)
    return (Canvas(CANVAS_COLS, CANVAS_ROWS).rect(0, 0, w, h, "$border")
            .circle(w // 2, h // 2, ORBIT, "$muted").line(w // 2, h // 2, x, y, "$secondary")
            .circle(x, y, 3, "$warning").text(1, 0, f"frame {frame}", "$muted"))


def plots() -> list:
    xs = [i / 3 for i in range(CURVE)]
    curve = Plot("sine and points", grow=2).line(xs, [math.sin(x) for x in xs], label="sin").scatter(
        xs[::3], [math.cos(x) for x in xs[::3]], color="$warning", label="cos")
    return [row(curve, Plot("sales", grow=1).bars(SALES, WEEK, color="$success"), gap=2)]


def section(s: State, ctx: Ctx) -> list:
    match SECTIONS[s.section]:
        case "Canvas":
            return [canvas(ctx.frame), Text("each method returns a new Canvas; the frame moves the ball",
                                            style="$muted")]
        case "Plot":
            return plots()
        case "QR Code":
            return [row(Text("text ", style="$muted"), Input(s.text, focused=ctx.focused, id="qr", grow=1)),
                    QRCode(s.text.value, level="L", quiet_zone=1)]
    return [row(Pixels(HEART, {"r": "$error"}), Text("   "), Image(BITMAP, width=GRADIENT_SIZE),
                Text("  Pixels (text + colors) and Image from a Bitmap.from_rows", style="$muted"))]


def view(s: State, ctx: Ctx):
    return col(Tabs(SECTIONS, s.section, id="section"), *section(s, ctx), gap=1)


update = Update()


@update.key("tab", "shift+tab", help="next section")
def next_section(s: State, key) -> State:
    return s.set(section=(s.section + (-1 if key.name == "shift+tab" else 1)) % len(SECTIONS))


@update.on(Click, target=("section", int))
def click_section(s: State, msg: Click) -> State:
    return s.set(section=msg.target[1])


update.bind("text", when=lambda s: s.section == SECTIONS.index("QR Code"))


PAGE = Page("Graphics", "Visual", "Canvas, Plot, QRCode, Pixels and Image", view, '''
Canvas(40, 10).circle(40, 20, 12, "$muted").line(0, 0, 79, 39, "$primary")
Plot().line(xs, ys, label="sin").scatter(xs, zs)   Plot().bars(values, names)
QRCode(m.text.value)    Pixels("#.#", {"#": "$error", ".": None})   Image(bmp)
''', State(), update, typing=lambda s: s.section == SECTIONS.index("QR Code"))
