"""An asciicast exported as an animated SVG (real text) or, through `agg` when present, as a GIF."""

import json
import re
import subprocess

import pytest

from tuitela.render import cast
from tuitela.render.cast import MAX_CAST_BYTES, cast_to_svg, export_gif, gif_argv, svg_from_cast


def make_cast(*events, size=(10, 2)) -> str:
    header = {"version": 2, "width": size[0], "height": size[1]}
    return "\n".join([json.dumps(header), *(json.dumps(list(e)) for e in events)]) + "\n"


def frames(svg: str) -> list[str]:
    return re.findall(r'<g class="frame".*?</g>', svg, re.DOTALL)


def test_one_frame_per_change_with_the_delays_of_the_cast():
    svg = svg_from_cast(make_cast((0.5, "o", "one"), (1.0, "o", "\r\ntwo"), (3.0, "o", "!")))
    assert len(frames(svg)) == 3
    starts = [float(k.split(";")[1]) for k in re.findall(r'keyTimes="([^"]+)"', svg)]
    assert starts == pytest.approx([0.0, 0.5 / 3.5, 2.5 / 3.5], abs=1e-4)  # at 0, 0.5 and 2.5 s of 3.5 s
    assert 'dur="3.500s"' in svg  # the last frame rests for a second before the loop restarts


def test_text_is_escaped():
    svg = svg_from_cast(make_cast((0.1, "o", "<b>&\"'")))
    assert "&lt;b&gt;&amp;" in svg
    assert "<b>" not in svg


def test_control_characters_never_reach_the_svg():
    svg = svg_from_cast(make_cast((0.1, "o", "a\x00b\x1b]0;evil\x07c\ufffe\x9bd")))
    assert not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ufffe\uffff]", svg)


def test_colors_and_attributes_are_drawn():
    svg = svg_from_cast(make_cast((0.1, "o", "\x1b[1;38;2;255;0;0;44mhi")))
    assert 'fill="#ff0000"' in svg and 'font-weight="bold"' in svg
    assert "<rect" in svg


def test_events_close_together_share_a_frame():
    svg = svg_from_cast(make_cast((0.100, "o", "a"), (0.101, "o", "b"), (0.5, "o", "c")))
    assert len(frames(svg)) == 2


def test_input_events_are_ignored_and_identical_frames_merge():
    svg = svg_from_cast(make_cast((0.1, "o", "a"), (0.5, "i", "x"), (1.0, "o", "")))
    assert len(frames(svg)) == 1


@pytest.mark.parametrize("text", [
    "",
    "not json\n",
    '{"version": 3, "width": 10, "height": 2}\n',
    '{"version": 2, "width": 0, "height": 2}\n',
    '{"version": 2, "width": "a", "height": 2}\n',
    '{"version": 2, "width": 99999, "height": 2}\n',
    make_cast((0.1, "o")),
    make_cast(("x", "o", "a")),
    make_cast((-1, "o", "a")),
    make_cast((0.1, "o", 5)),
    make_cast((1.0, "o", "a"), (0.5, "o", "b")),
])
def test_a_malformed_cast_fails_clearly(text):
    with pytest.raises(ValueError, match="cast"):
        svg_from_cast(text)


def test_a_cast_without_output_fails():
    with pytest.raises(ValueError, match="no output"):
        svg_from_cast(make_cast())


def test_a_huge_cast_is_refused(tmp_path):
    path = tmp_path / "big.cast"
    path.write_bytes(b"x" * (MAX_CAST_BYTES + 1))
    with pytest.raises(ValueError, match="too large"):
        cast_to_svg(path)


def test_too_many_frames_fail(monkeypatch):
    monkeypatch.setattr(cast, "MAX_FRAMES", 2)
    with pytest.raises(ValueError, match="frames"):
        svg_from_cast(make_cast((1, "o", "a"), (2, "o", "b"), (3, "o", "c")))


def test_a_cast_is_read_from_a_path(tmp_path):
    path = tmp_path / "t.cast"
    path.write_text(make_cast((0.1, "o", "hi")), encoding="utf-8")
    assert len(frames(cast_to_svg(path))) == 1


def test_gif_argv_is_a_list():
    assert gif_argv("a b.cast", "o.gif", "/bin/agg") == ["/bin/agg", "--", "a b.cast", "o.gif"]


def test_gif_without_agg_says_how_to_install_it(monkeypatch):
    monkeypatch.setattr(cast.shutil, "which", lambda name: None)
    with pytest.raises(FileNotFoundError, match="agg"):
        export_gif("tour.cast", "tour.gif")


def test_gif_runs_agg_with_an_argv_list(monkeypatch):
    calls = []
    monkeypatch.setattr(cast.shutil, "which", lambda name: "/usr/bin/agg")
    monkeypatch.setattr(cast.subprocess, "run", lambda argv, **kw: calls.append((argv, kw)) or
                        subprocess.CompletedProcess(argv, 0))
    export_gif("tour.cast", "tour.gif")
    argv, kw = calls[0]
    assert argv == ["/usr/bin/agg", "--", "tour.cast", "tour.gif"]
    assert kw.get("shell") is not True and kw["check"] is True
