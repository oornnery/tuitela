"""Any SVG drawn into RGBA pixels (a `Bitmap` in graphics/image.py): rect, circle, ellipse, line, polyline, polygon
and path, filled and stroked with solid colors (fill, stroke, stroke-width, opacity), nested groups and transforms,
scaled from the viewBox. Pure Python and without anti-aliasing: the picture is shown in terminal cells, far
coarser than its pixels."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from xml.etree.ElementTree import Element  # nosec B405 - the tree comes from read.parse

from .path import Point, Subpath, flatten
from .read import color, length, numbers, tag

SVG_PIXELS = 256  # the longest side of the bitmap an SVG is drawn into
ELLIPSE_STEPS = 48  # segments of a circle or an ellipse
DEFAULT_SIZE = 100.0  # an SVG with no size and no viewBox
SKIPPED = frozenset({"defs", "symbol", "clipPath", "mask", "pattern", "marker", "title", "desc", "metadata",
                     "style", "script", "linearGradient", "radialGradient", "text", "foreignObject"})
Matrix = tuple[float, float, float, float, float, float]  # a b c d e f, as in matrix()
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
RGBA = 4
ROTATE_ABOUT = 3  # rotate(angle, cx, cy)
OPAQUE = 255


@dataclass(frozen=True, slots=True)
class Paint:
    """What a shape inherits from its groups."""

    fill: tuple[int, int, int] | None = (0, 0, 0)
    stroke: tuple[int, int, int] | None = None
    width: float = 1.0
    opacity: float = 1.0
    fill_opacity: float = 1.0
    stroke_opacity: float = 1.0
    evenodd: bool = False


def rasterize(root: Element, size: int = SVG_PIXELS) -> tuple[int, int, bytes]:
    """The SVG `root` (from `read.parse`) drawn into (width, height, RGBA bytes), the longest side `size`."""
    vx, vy, vw, vh = _view_box(root)
    scale = size / max(vw, vh)
    w, h = max(1, round(vw * scale)), max(1, round(vh * scale))
    canvas = bytearray(w * h * RGBA)
    _draw(root, (scale, 0.0, 0.0, scale, -vx * scale, -vy * scale), Paint(), Canvas(w, h, canvas))
    return w, h, bytes(canvas)


def _view_box(root: Element) -> tuple[float, float, float, float]:
    box = numbers(root.get("viewBox"))
    if len(box) == RGBA and box[2] > 0 and box[3] > 0:
        return box[0], box[1], box[2], box[3]
    w = length(root.get("width"), DEFAULT_SIZE)
    h = length(root.get("height"), DEFAULT_SIZE)
    return 0.0, 0.0, w if w > 0 else DEFAULT_SIZE, h if h > 0 else DEFAULT_SIZE


@dataclass(frozen=True, slots=True)
class Canvas:
    width: int
    height: int
    data: bytearray


def _draw(el: Element, ctm: Matrix, paint: Paint, canvas: Canvas) -> None:
    name = tag(el)
    if name in SKIPPED or _style(el, "display") == "none" or _style(el, "visibility") == "hidden":
        return
    ctm = _multiply(ctm, _transform(el.get("transform") or ""))
    paint = _paint(el, paint)
    paths = _shape(el, name)
    if paths:
        _fill_and_stroke(paths, ctm, paint, canvas)
    for child in el:
        _draw(child, ctm, paint, canvas)


def _style(el: Element, name: str) -> str | None:
    """A presentation attribute, the inline `style` winning over it."""
    for part in (el.get("style") or "").split(";"):
        key, _, value = part.partition(":")
        if key.strip() == name:
            return value.strip()
    return el.get(name)


def _paint(el: Element, inherited: Paint) -> Paint:
    changes: dict = {}
    for name, field in (("fill", "fill"), ("stroke", "stroke")):
        value = _style(el, name)
        if value is not None:
            changes[field] = color(value)
    for name, field in (("stroke-width", "width"), ("opacity", "opacity"), ("fill-opacity", "fill_opacity"),
                        ("stroke-opacity", "stroke_opacity")):
        value = _style(el, name)
        if value is not None and numbers(value):
            factor = inherited.opacity if field == "opacity" else 1.0
            changes[field] = numbers(value)[0] * factor
    if _style(el, "fill-rule") is not None:
        changes["evenodd"] = _style(el, "fill-rule") == "evenodd"
    return replace(inherited, **changes) if changes else inherited


def _shape(el: Element, name: str) -> list[Subpath]:
    """The outline of a shape element in its own units; [] for groups and what is not drawn."""
    g = el.get
    if name == "path":
        return flatten(g("d") or "")
    if name == "rect":
        x, y, w, h = length(g("x")), length(g("y")), length(g("width")), length(g("height"))
        return [([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)] if w > 0 and h > 0 else []
    if name in ("circle", "ellipse"):
        r = length(g("r"))
        rx, ry = (r, r) if name == "circle" else (length(g("rx")), length(g("ry")))
        return _ellipse(length(g("cx")), length(g("cy")), rx, ry)
    if name == "line":
        return [([(length(g("x1")), length(g("y1"))), (length(g("x2")), length(g("y2")))], False)]
    if name in ("polyline", "polygon"):
        values = numbers(g("points"))
        points = list(zip(values[0::2], values[1::2], strict=False))  # an odd last number is dropped
        return [(points, name == "polygon")] if len(points) > 1 else []
    return []


def _ellipse(cx: float, cy: float, rx: float, ry: float) -> list[Subpath]:
    if rx <= 0 or ry <= 0:
        return []
    steps = [2 * math.pi * k / ELLIPSE_STEPS for k in range(ELLIPSE_STEPS)]
    return [([(cx + rx * math.cos(t), cy + ry * math.sin(t)) for t in steps], True)]


def _transform(text: str) -> Matrix:
    """The matrix of a `transform` attribute (matrix, translate, scale, rotate, skewX, skewY, in order)."""
    m = IDENTITY
    for part in text.replace(")", ")\n").splitlines():
        name, _, args = part.strip().partition("(")
        m = _multiply(m, _one(name.strip(), numbers(args)))
    return m


def _one(name: str, a: list[float]) -> Matrix:
    if not a:
        return IDENTITY
    if name == "matrix":
        return (a[0], a[1], a[2], a[3], a[4], a[5]) if len(a) == len(IDENTITY) else IDENTITY
    second = a[1] if len(a) > 1 else None
    if name == "translate":
        return 1.0, 0.0, 0.0, 1.0, a[0], second or 0.0
    if name == "scale":
        return a[0], 0.0, 0.0, a[0] if second is None else second, 0.0, 0.0
    if name == "rotate":
        return _rotate(a)
    k = math.tan(math.radians(a[0]))
    return {"skewX": (1.0, 0.0, k, 1.0, 0.0, 0.0), "skewY": (1.0, k, 0.0, 1.0, 0.0, 0.0)}.get(name, IDENTITY)


def _rotate(a: list[float]) -> Matrix:
    """rotate(angle) or rotate(angle, cx, cy)."""
    t = math.radians(a[0])
    rot: Matrix = (math.cos(t), math.sin(t), -math.sin(t), math.cos(t), 0.0, 0.0)
    if len(a) < ROTATE_ABOUT:
        return rot
    move: Matrix = (1.0, 0.0, 0.0, 1.0, a[1], a[2])
    return _multiply(_multiply(move, rot), (1.0, 0.0, 0.0, 1.0, -a[1], -a[2]))


def _multiply(m: Matrix, n: Matrix) -> Matrix:
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (a * a2 + c * b2, b * a2 + d * b2, a * c2 + c * d2, b * c2 + d * d2, a * e2 + c * f2 + e,
            b * e2 + d * f2 + f)


def _apply(m: Matrix, p: Point) -> Point:
    a, b, c, d, e, f = m
    return a * p[0] + c * p[1] + e, b * p[0] + d * p[1] + f


def _fill_and_stroke(paths: list[Subpath], ctm: Matrix, paint: Paint, canvas: Canvas) -> None:
    placed = [([_apply(ctm, p) for p in points], closed) for points, closed in paths]
    if paint.fill is not None:
        alpha = round(OPAQUE * paint.opacity * paint.fill_opacity)
        _fill(canvas, [pts for pts, _ in placed], paint.fill + (alpha,), paint.evenodd)
    if paint.stroke is not None and paint.width > 0:
        half = paint.width * math.sqrt(abs(ctm[0] * ctm[3] - ctm[1] * ctm[2])) / 2
        alpha = round(OPAQUE * paint.opacity * paint.stroke_opacity)
        quads = [_quad(p, q, max(half, 0.5)) for pts, closed in placed
                 for p, q in zip(pts, pts[1:] + (pts[:1] if closed else []), strict=False)]
        _fill(canvas, [q for q in quads if q], paint.stroke + (alpha,), False)


def _quad(p: Point, q: Point, half: float) -> list[Point]:
    """The segment p-q as a band `half` wide on each side."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    n = math.hypot(dx, dy)
    if not n:
        return []
    ox, oy = -dy / n * half, dx / n * half
    return [(p[0] + ox, p[1] + oy), (q[0] + ox, q[1] + oy), (q[0] - ox, q[1] - oy), (p[0] - ox, p[1] - oy)]


def _fill(canvas: Canvas, polygons: list[list[Point]], rgba: tuple[int, ...], evenodd: bool) -> None:
    """Scanline fill at pixel centers, nonzero or even-odd, blended over what is drawn."""
    edges = [(p, q) for pts in polygons for p, q in zip(pts, pts[1:] + pts[:1], strict=True) if p[1] != q[1]]
    if not edges or rgba[3] == 0:
        return
    top = max(0, math.floor(min(min(p[1], q[1]) for p, q in edges)))
    bottom = min(canvas.height, math.ceil(max(max(p[1], q[1]) for p, q in edges)))
    for y in range(top, bottom):
        for x0, x1 in _spans(edges, y + 0.5, evenodd):
            _blend_row(canvas, y, max(0, round(x0)), min(canvas.width, round(x1)), rgba)


def _spans(edges: list[tuple[Point, Point]], cy: float, evenodd: bool) -> list[tuple[float, float]]:
    crossings = []
    for (x0, y0), (x1, y1) in edges:
        if (y0 <= cy < y1) or (y1 <= cy < y0):
            crossings.append((x0 + (cy - y0) * (x1 - x0) / (y1 - y0), 1 if y1 > y0 else -1))
    crossings.sort()
    spans, winding = [], 0
    for i, (x, step) in enumerate(crossings[:-1]):
        winding = winding + 1 if evenodd else winding + step
        inside = winding % 2 == 1 if evenodd else winding != 0
        if inside:
            spans.append((x, crossings[i + 1][0]))
    return spans


def _blend_row(canvas: Canvas, y: int, x0: int, x1: int, rgba: tuple[int, ...]) -> None:
    r, g, b, a = rgba
    data, row = canvas.data, y * canvas.width
    for x in range(x0, x1):
        i = (row + x) * RGBA
        if a == OPAQUE:
            data[i:i + RGBA] = bytes((r, g, b, OPAQUE))
            continue
        keep = OPAQUE - a
        data[i] = (r * a + data[i] * keep) // OPAQUE
        data[i + 1] = (g * a + data[i + 1] * keep) // OPAQUE
        data[i + 2] = (b * a + data[i + 2] * keep) // OPAQUE
        data[i + 3] = min(OPAQUE, a + data[i + 3] * keep // OPAQUE)
