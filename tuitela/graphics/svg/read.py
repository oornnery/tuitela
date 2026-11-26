"""Reading an SVG safely: a size limit, no DTD (so no entity expansion, no external entities), and the attribute
values both the screen reader and the rasterizer need: numbers, lengths and colors."""

from __future__ import annotations

import re
from xml.etree.ElementTree import Element, ParseError, fromstring  # nosec B405 - parsed only after _check

MAX_SVG_BYTES = 2_000_000  # larger files are not previewed
SVG_NS = "{http://www.w3.org/2000/svg}"
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
NAMED = {  # the CSS color names an icon is likely to use; others fall back to black
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0), "green": (0, 128, 0), "lime": (0, 255, 0),
    "blue": (0, 0, 255), "yellow": (255, 255, 0), "cyan": (0, 255, 255), "aqua": (0, 255, 255),
    "magenta": (255, 0, 255), "fuchsia": (255, 0, 255), "gray": (128, 128, 128), "grey": (128, 128, 128),
    "silver": (192, 192, 192), "maroon": (128, 0, 0), "olive": (128, 128, 0), "navy": (0, 0, 128),
    "purple": (128, 0, 128), "teal": (0, 128, 128), "orange": (255, 165, 0), "pink": (255, 192, 203),
    "brown": (165, 42, 42), "gold": (255, 215, 0), "indigo": (75, 0, 130), "violet": (238, 130, 238),
}
RGB = 3
BYTE = 255


def is_svg(data: bytes) -> bool:
    head = data[:512].lstrip().lower()
    return head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in data[:4096].lower())


def parse(data: bytes) -> Element:
    """The root `<svg>` element. Raises ValueError for a file too large, with a DTD, or not well formed."""
    if len(data) > MAX_SVG_BYTES:
        raise ValueError(f"SVG too large ({len(data)} bytes)")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:  # entities could expand without end: refused
        raise ValueError("SVG with a DTD is not read")
    try:
        root = fromstring(data)  # noqa: S314  # nosec B314 - no DTD, so no entity expansion
    except ParseError as e:
        raise ValueError(f"SVG: {e}") from None
    if tag(root) != "svg":
        raise ValueError("not an SVG")
    return root


def tag(el: Element) -> str:
    return el.tag.removeprefix(SVG_NS) if isinstance(el.tag, str) else ""


def numbers(text: str | None) -> list[float]:
    return [float(n) for n in NUMBER.findall(text or "")]


def length(text: str | None, default: float = 0.0, whole: float = 0.0) -> float:
    """A length in user units ("12", "12px", "50%" of `whole`)."""
    if not text:
        return default
    found = numbers(text)
    if not found:
        return default
    return found[0] * whole / 100 if text.strip().endswith("%") else found[0]


def color(text: str | None) -> tuple[int, int, int] | None:
    """An RGB color, or None for "none", "transparent" and what is not understood."""
    value = (text or "").strip().lower()
    if value.startswith("#"):
        return _hex(value[1:])
    if value.startswith("rgb"):
        parts = numbers(value)
        if len(parts) < RGB:
            return None
        r, g, b = (max(0, min(BYTE, round(p * BYTE / 100 if "%" in value else p))) for p in parts[:RGB])
        return r, g, b
    return NAMED.get(value)


def _hex(digits: str) -> tuple[int, int, int] | None:
    if len(digits) in (3, 4):
        digits = "".join(c * 2 for c in digits[:3])
    if len(digits) not in (6, 8):
        return None
    try:
        return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)
    except ValueError:
        return None
