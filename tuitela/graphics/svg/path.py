"""SVG path data (`d="M 0 0 L 10 0 C ..."`) flattened into polylines: lines stay, curves and arcs become short
segments. Each subpath is a list of points and whether it is closed."""

from __future__ import annotations

import math
import re
from itertools import pairwise

CURVE_STEPS = 12  # segments per Bézier curve or arc
TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}
Point = tuple[float, float]
Subpath = tuple[list[Point], bool]


class _Pen:
    """Where the path is, the start of the subpath and the last control point (for S and T)."""

    def __init__(self) -> None:
        self.x = self.y = self.sx = self.sy = 0.0
        self.control: Point | None = None
        self.paths: list[Subpath] = []
        self.points: list[Point] = []

    def end(self, closed: bool) -> None:
        if len(self.points) > 1:
            self.paths.append((self.points, closed))
        self.points = []

    def move(self, x: float, y: float) -> None:
        self.end(False)
        self.x, self.y, self.sx, self.sy = x, y, x, y
        self.points = [(x, y)]

    def line(self, x: float, y: float) -> None:
        if not self.points:
            self.points = [(self.x, self.y)]
        self.points.append((x, y))
        self.x, self.y = x, y

    def close(self) -> None:
        self.line(self.sx, self.sy)
        self.end(True)
        self.x, self.y = self.sx, self.sy


def flatten(d: str) -> list[Subpath]:
    """The subpaths of path data. Malformed data stops where it breaks (as browsers do)."""
    pen, tokens, i, cmd = _Pen(), TOKEN.findall(d or ""), 0, ""
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd, i = tokens[i], i + 1
        if not cmd:
            break
        n = ARGS[cmd.upper()]
        chunk = tokens[i:i + n]
        if len(chunk) < n or any(t.isalpha() for t in chunk):
            break
        args = [float(t) for t in chunk]
        i += n
        _step(pen, cmd, args)
        if cmd == "M":
            cmd = "L"  # pairs after a moveto are lines
        elif cmd == "m":
            cmd = "l"
        if n == 0:
            cmd = ""
    pen.end(False)
    return pen.paths


def _step(pen: _Pen, cmd: str, a: list[float]) -> None:
    rel = cmd.islower()
    ox, oy = (pen.x, pen.y) if rel else (0.0, 0.0)
    kind = cmd.upper()
    if kind == "M":
        pen.move(ox + a[0], oy + a[1])
    elif kind == "L":
        pen.line(ox + a[0], oy + a[1])
    elif kind == "H":
        pen.line(ox + a[0] if rel else a[0], pen.y)
    elif kind == "V":
        pen.line(pen.x, oy + a[0] if rel else a[0])
    elif kind == "Z":
        pen.close()
    elif kind == "A":
        _arc(pen, a[0], a[1], a[2], (bool(a[3]), bool(a[4])), (ox + a[5], oy + a[6]))
    else:
        _curve(pen, kind, [v + (ox if j % 2 == 0 else oy) for j, v in enumerate(a)])
        return
    pen.control = None


def _curve(pen: _Pen, kind: str, a: list[float]) -> None:
    """C, S, Q and T (absolute values): the control points, then the curve as segments."""
    start = (pen.x, pen.y)
    mirror = (2 * pen.x - pen.control[0], 2 * pen.y - pen.control[1]) if pen.control else start
    if kind == "C":
        controls, end = [(a[0], a[1]), (a[2], a[3])], (a[4], a[5])
    elif kind == "S":
        controls, end = [mirror, (a[0], a[1])], (a[2], a[3])
    elif kind == "Q":
        controls, end = [(a[0], a[1])], (a[2], a[3])
    else:  # T
        controls, end = [mirror], (a[0], a[1])
    for k in range(1, CURVE_STEPS + 1):
        pen.line(*_bezier([start, *controls, end], k / CURVE_STEPS))
    pen.control = controls[-1]


def _bezier(points: list[Point], t: float) -> Point:
    while len(points) > 1:
        points = [((1 - t) * x0 + t * x1, (1 - t) * y0 + t * y1) for (x0, y0), (x1, y1) in pairwise(points)]
    return points[0]


def _arc(pen: _Pen, rx: float, ry: float, angle: float, flags: tuple[bool, bool], end: Point) -> None:
    """An elliptical arc (SVG endpoint form) as segments; a zero radius is a line."""
    x1, y1 = pen.x, pen.y
    x2, y2 = end
    rx, ry = abs(rx), abs(ry)
    if not rx or not ry or (x1, y1) == (x2, y2):
        pen.line(x2, y2)
        return
    phi = math.radians(angle)
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    px, py = cos * dx + sin * dy, -sin * dx + cos * dy
    scale = px * px / (rx * rx) + py * py / (ry * ry)
    if scale > 1:  # radii too small for the endpoints: grown just enough
        rx, ry = rx * math.sqrt(scale), ry * math.sqrt(scale)
    large, sweep = flags
    num = rx * rx * ry * ry - rx * rx * py * py - ry * ry * px * px
    root = math.sqrt(max(0.0, num / (rx * rx * py * py + ry * ry * px * px))) * (-1 if large == sweep else 1)
    cx_, cy_ = root * rx * py / ry, -root * ry * px / rx
    cx, cy = cos * cx_ - sin * cy_ + (x1 + x2) / 2, sin * cx_ + cos * cy_ + (y1 + y2) / 2
    start = math.atan2((py - cy_) / ry, (px - cx_) / rx)
    delta = math.atan2((-py - cy_) / ry, (-px - cx_) / rx) - start
    if sweep and delta < 0:
        delta += 2 * math.pi
    elif not sweep and delta > 0:
        delta -= 2 * math.pi
    for k in range(1, CURVE_STEPS + 1):
        t = start + delta * k / CURVE_STEPS
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pen.line(cos * ex - sin * ey + cx, sin * ex + cos * ey + cy)
