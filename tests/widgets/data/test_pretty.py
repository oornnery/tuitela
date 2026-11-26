"""Pretty (a Python value indented and colored) and Traceback (an exception with its frames)."""

import os
from dataclasses import dataclass

from tuitela import Model
from tuitela.render.node import render, render_to_string
from tuitela.widgets.data.pretty import Pretty, Traceback

WIDE = 80


@dataclass(frozen=True)
class Point:
    x: int
    y: int


class Settings(Model):
    name: str = "tela"
    size: tuple[int, int] = (80, 24)


def text(node, w: int = WIDE, h: int = 60) -> list[str]:
    return render_to_string(node, w, h).splitlines()


def test_a_short_value_stays_on_one_line_like_its_repr():
    value = {"a": [1, 2.5, None], "b": (True,), "c": {3}}
    assert text(Pretty(value)) == [repr(value)]
    assert text(Pretty(Point(1, 2))) == ["Point(x=1, y=2)"]
    assert text(Pretty(Settings())) == ["Settings(name='tela', size=(80, 24))"]
    assert text(Pretty(())) == ["()"] and text(Pretty(set())) == ["set()"] and text(Pretty("x")) == ["'x'"]


def test_a_long_value_is_indented_one_item_a_line():
    value = {"name": "tuitela", "tags": ("tui", "python", "terminal"), "nested": {"deep": list(range(30))}}
    lines = text(Pretty(value), 100)
    assert lines[0] == "{" and lines[-1] == "}"
    assert lines[1] == "    'name': 'tuitela',"
    assert lines[2] == "    'tags': ('tui', 'python', 'terminal'),"  # short enough: one line inside
    assert lines[3] == "    'nested': {" and lines[4] == "        'deep': ["
    assert lines[5] == "            0," and lines[-4:] == ["            29", "        ]", "    }", "}"]


def test_a_value_folds_to_the_room_it_gets():
    assert text(Pretty({"a": 1, "b": 2}), 12) == ["{", "    'a': 1,", "    'b': 2", "}"]
    assert Pretty({"a": 1}).measure(40) == (len("{'a': 1}"), 1)


def test_values_are_colored_by_kind():
    buf = render(Pretty(["s", 1, None]), 20, 1)
    string, number, constant, bracket = buf.styles[1], buf.styles[6], buf.styles[9], buf.styles[0]
    assert len({string, number, constant, bracket}) == 4


def test_a_value_that_holds_itself_stops_at_the_loop():
    loop: list = [1]
    loop.append(loop)
    assert text(Pretty(loop)) == ["[1, [...]]"]


def fail() -> None:
    raise ValueError("bad value")


def test_a_traceback_shows_the_frames_their_code_and_the_error():
    try:
        try:
            fail()
        except ValueError as err:
            raise RuntimeError("could not load") from err
    except RuntimeError as exc:
        caught = exc
    lines = text(Traceback(caught), 120, 30)
    assert lines[0] == "Traceback (most recent call last):"
    here = os.path.join("tests", "widgets", "data", "test_pretty.py:")  # a path inside the folder reads short
    assert any(here in line and line.endswith(" in fail") for line in lines)
    assert '    raise ValueError("bad value")' in lines
    assert "ValueError: bad value" in lines and lines[-1] == "RuntimeError: could not load"
    assert any("direct cause" in line for line in lines)
    buf = render(Traceback(caught), 120, 30)
    last = len(lines) - 1
    assert buf.styles[last * 120] != buf.styles[0]  # the error has its own color


def test_an_exception_never_raised_shows_only_its_error():
    assert text(Traceback(KeyError("k"))) == ["KeyError: 'k'"]
