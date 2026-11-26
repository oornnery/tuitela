"""Bullets: a static list of text with bullets, numbers, letters or roman numerals, nested by level."""

import pytest

from tuitela.render.node import render, render_to_string
from tuitela.widgets.data.bullets import Bullets


def lines(node, w: int = 30, h: int = 12) -> list[str]:
    return render_to_string(node, w, h).splitlines()


def test_bullets_nest_with_a_marker_of_their_own_per_level():
    assert lines(Bullets(("one", "two", ("a", ("deep",), "b"), "three"))) == [
        " • one", " • two", "   ◦ a", "     ▪ deep", "   ◦ b", " • three"]


def test_numbers_letters_and_roman_numerals_line_up_on_the_right():
    ten = tuple(f"item {n}" for n in range(1, 11))
    numbered = lines(Bullets(ten, marker="1."))
    assert numbered[0] == "  1. item 1" and numbered[9] == " 10. item 10"
    assert lines(Bullets(("x", "y", "z", "w"), marker="i.")) == ["   i. x", "  ii. y", " iii. z", "  iv. w"]
    letters = lines(Bullets(tuple("abcdefghijklmnopqrstuvwxyz") + ("next",), marker="a."), h=30)
    assert letters[0] == "  a. a" and letters[26] == " aa. next"


def test_a_nested_level_counts_from_one_again():
    assert lines(Bullets(("one", ("x", "y"), "two"), marker="1.")) == [" 1. one", "    1. x", "    2. y", " 2. two"]


def test_a_long_item_wraps_under_its_own_text_and_the_marker_is_colored():
    out = lines(Bullets(("a long item that wraps",)), 12)
    assert out == [" • a long", "   item that", "   wraps"]
    buf = render(Bullets(("x",)), 5, 1)
    assert buf.styles[1] != buf.styles[3]
    with pytest.raises(ValueError, match="marker"):
        Bullets(("x",), marker="-")  # ty: ignore[invalid-argument-type]
