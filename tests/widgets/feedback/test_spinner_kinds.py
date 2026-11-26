"""Spinner(kind=...): named frame sets, today's dots as the default."""

import pytest

from tuitela.render.node import RenderContext, render
from tuitela.widgets.feedback.spinner import SPINNER_FPS, SPINNERS, Spinner


def frame_at(spinner: Spinner, frame: int) -> str:
    return render(spinner, 2, 1, ctx=RenderContext({}, None, now=(frame + 0.5) / SPINNER_FPS)).lines()[0].strip()


@pytest.mark.parametrize("kind", list(SPINNERS))
def test_a_named_set_steps_through_its_frames(kind):
    frames = SPINNERS[kind]
    assert [frame_at(Spinner(kind=kind), i) for i in range(len(frames) + 1)] == [*frames, frames[0]]


def test_the_default_is_the_dots_and_frames_still_win():
    assert Spinner().frames == SPINNERS["dots"] == "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
    assert Spinner(kind="line", frames="ab").frames == "ab"
    with pytest.raises(ValueError, match="kind"):
        Spinner(kind="moon")  # ty: ignore[invalid-argument-type]
