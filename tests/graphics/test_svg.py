"""SVG without dependencies: safe reading, paths, the rasterizer and tuitela captures drawn back as their cells."""

import pytest

from tuitela import Col, Image, Text
from tuitela.graphics.image import decode_svg, load_bitmap, load_screen
from tuitela.graphics.svg.path import flatten
from tuitela.graphics.svg.read import MAX_SVG_BYTES, color, is_svg, parse
from tuitela.render.export import to_svg
from tuitela.render.node import render, render_to_string

RED = (255, 0, 0, 255)
CLEAR = (0, 0, 0, 0)


def svg(body: str, box: str = "0 0 10 10") -> bytes:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{body}</svg>'.encode()


def test_only_a_plain_svg_is_read():
    assert is_svg(b'<?xml version="1.0"?>\n<svg></svg>') and not is_svg(b"\x89PNG")
    with pytest.raises(ValueError, match="DTD"):
        parse(b'<!DOCTYPE svg [<!ENTITY a "aaaa">]><svg>&a;</svg>')  # no entity expansion, ever
    with pytest.raises(ValueError, match="too large"):
        parse(b"<svg>" + b" " * MAX_SVG_BYTES + b"</svg>")
    with pytest.raises(ValueError, match="not an SVG"):
        parse(b"<html></html>")
    with pytest.raises(ValueError, match="SVG"):
        parse(b"<svg><rect></svg>")


def test_colors_in_the_forms_icons_use():
    assert color("#f00") == (255, 0, 0) and color("#00ff00") == (0, 255, 0) and color("#0000ff80") == (0, 0, 255)
    assert color("rgb(10, 20, 30)") == (10, 20, 30) and color("rgb(100%, 0%, 50%)") == (255, 0, 128)
    assert color("navy") == (0, 0, 128) and color("none") is None and color("url(#g)") is None


def test_paths_become_polylines():
    assert flatten("M0 0 H10 V10 h-10 z") == [([(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)], True)]
    points, closed = flatten("M0 0 C0 10 10 10 10 0")[0]
    assert points[-1] == (10, 0) and not closed and len(points) > 2  # a curve is many short segments
    arc, _ = flatten("M0 5 A5 5 0 0 1 10 5")[0]
    assert arc[-1] == pytest.approx((10, 5)) and min(y for _, y in arc) == pytest.approx(0, abs=0.2)
    assert flatten("M0 0 L5") == []  # broken data stops where it breaks


def test_shapes_are_filled_and_stroked():
    bmp = decode_svg(svg('<rect x="0" y="0" width="5" height="10" fill="red"/>'))
    w = bmp.width
    assert bmp.pixel(w // 4, w // 2) == RED and bmp.pixel(3 * w // 4, w // 2) == CLEAR
    ring = decode_svg(svg('<circle cx="5" cy="5" r="4" fill="none" stroke="#00f" stroke-width="1"/>'))
    middle, edge = ring.width // 2, ring.width // 10
    assert ring.pixel(middle, middle) == CLEAR and ring.pixel(edge, middle)[2] == 255


def test_groups_pass_their_paint_and_transforms_down():
    bmp = decode_svg(svg('<g fill="red" transform="translate(5 0)"><rect width="5" height="10"/></g>'))
    w = bmp.width
    assert bmp.pixel(w // 4, w // 2) == CLEAR and bmp.pixel(3 * w // 4, w // 2) == RED


def test_even_odd_leaves_a_hole():
    hole = svg('<path fill-rule="evenodd" fill="red" d="M0 0 H10 V10 H0 Z M3 3 H7 V7 H3 Z"/>')
    bmp = decode_svg(hole)
    assert bmp.pixel(bmp.width // 2, bmp.width // 2) == CLEAR and bmp.pixel(1, 1) == RED


def test_an_icon_shows_through_image():
    icon = svg('<circle cx="5" cy="5" r="5" fill="#e33"/>')
    assert not isinstance(load_bitmap(icon), str)
    assert "█" in render_to_string(Image(icon), 10, 5) or "▀" in render_to_string(Image(icon), 10, 5)


def test_a_tuitela_capture_comes_back_as_its_cells(tmp_path):
    frame = render(Col(Text("hello", style="bold $primary on $surface"), Text("界 wide")), 12, 3)
    path = tmp_path / "shot.svg"
    path.write_text(to_svg(frame), encoding="utf-8")  # wide characters: not every OS writes UTF-8 by default
    screen = load_screen(str(path))
    assert screen is not None and (screen.width, screen.height) == (12, 3)
    again = render(Image(str(path)), 12, 3)
    assert again.lines()[:2] == frame.lines()[:2]
    assert again.styles[0][0] == frame.styles[0][0]  # the colors and bold come back too
    assert load_screen(svg('<rect width="5" height="5"/>')) is None  # any other SVG is a picture
