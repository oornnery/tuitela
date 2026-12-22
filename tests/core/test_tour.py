"""A recorded tour: the autopilot at a human pace, a visible pointer with a click ripple, and key captions."""

import asyncio
import json

import pytest

from tuitela import App, Col, Key, Model, Row, Text, Tour, Update
from tuitela.core.cues import Clock
from tuitela.core.pilot import find_target
from tuitela.render.style import cell_style

PACE = Tour(typing=0.1, step=0.5, pointer=False, captions=False)


class FakeClock(Clock):
    """The tour's clock in tests: `sleep` moves the time on at once."""

    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.t += seconds
        await asyncio.sleep(0)


class Notes(Model):
    text: str = ""


def typed(m: Notes, key: Key) -> Notes:
    return m.set(text=m.text + (key.name if len(key.name) == 1 else f"<{key.name}>"))


def make_update() -> Update:
    update = Update()
    update.on(Key)(typed)
    return update


def view(m: Notes):
    return Col(Text(m.text or "-"), Row(Text("ab "), Text("go", id="go")), Text(""), Text(""))


def tour_app(cast, clock: FakeClock) -> App:
    app = App(Notes(), make_update(), view, record=cast)
    app._clock = clock
    return app


def events(cast) -> list:
    return [json.loads(line) for line in cast.read_text().splitlines()[1:]]


def spy_frames(app: App, clock: FakeClock, monkeypatch) -> list:
    """(time, frame) of every frame written to the terminal and the cast."""
    frames = []
    output = app._output

    def spy(prev, buf):
        frames.append((clock.t, buf))
        return output(prev, buf)

    monkeypatch.setattr(app, "_output", spy)
    return frames


def row_text(buf, y: int) -> str:
    return "".join(buf.chars[y * buf.w : (y + 1) * buf.w])


def test_a_recorded_tour_types_and_steps_at_its_pace_and_the_cast_keeps_it(tmp_path):
    cast, clock = tmp_path / "tour.cast", FakeClock()

    async def script(pilot):
        await pilot.type("abc")
        await pilot.press("enter")

    final = tour_app(cast, clock).run(autopilot=script, headless=True, size=(20, 5), tour=PACE)
    assert final.text == "abc<enter>"
    assert [t for t, _, _ in events(cast)] == [0.0, 0.0, 0.1, 0.2, 0.7]  # a gap per character, a pause per step
    assert clock.t == pytest.approx(1.2)


def test_a_tour_without_a_recording_runs_at_once():
    clock = FakeClock()

    async def script(pilot):
        await pilot.type("abc")
        await pilot.press("enter")
        await pilot.click("go")

    app = App(Notes(), make_update(), view)
    app._clock = clock
    assert app.run(autopilot=script, headless=True, size=(20, 5), tour=Tour()).text == "abc<enter>"
    assert clock.t == 0.0


def test_a_tour_needs_an_autopilot_and_a_pace_of_zero_or_more():
    with pytest.raises(ValueError, match="autopilot"):
        App(Notes(), make_update(), view).run(tour=Tour())
    with pytest.raises(ValueError, match="typing"):
        Tour(typing=-1)


def test_a_click_shows_the_pointer_and_a_ripple_that_fades(tmp_path, monkeypatch):
    clock = FakeClock()
    app = tour_app(tmp_path / "tour.cast", clock)
    frames = spy_frames(app, clock, monkeypatch)
    at = []

    async def script(pilot):
        at.append(find_target(pilot.app._last, "go"))
        await pilot.click("go")
        assert "go" in pilot.screen()  # the pilot reads the frame without the marks

    app.run(autopilot=script, headless=True, size=(20, 5), tour=Tour(step=0.5, captions=False))
    x, y = at[0].x, at[0].y
    primary, secondary = cell_style(None, "$primary", 0)[1], cell_style(None, "$secondary", 0)[1]

    def bg(buf, cx, cy):
        return buf.styles[cy * buf.w + cx][1]

    clicked = [buf for t, buf in frames if t == 0.0][-1]
    faded = [buf for t, buf in frames if t == pytest.approx(0.3)]
    assert bg(clicked, x, y) == primary and bg(clicked, x + 1, y) == secondary and bg(clicked, x, y + 1) == secondary
    assert len(faded) == 1 and bg(faded[0], x, y) == primary and bg(faded[0], x + 1, y) != secondary
    assert bg(app._last, x, y) != primary  # screenshots and wait_for see the app alone


def test_key_captions_show_the_keys_and_expire(tmp_path, monkeypatch):
    clock = FakeClock()
    app = tour_app(tmp_path / "tour.cast", clock)
    frames = spy_frames(app, clock, monkeypatch)
    screens = []

    async def script(pilot):
        await pilot.press("down")
        await pilot.type("hi")
        screens.append(pilot.screen())
        await pilot.pause(2)

    app.run(autopilot=script, headless=True, size=(20, 5), tour=Tour(typing=0.1, step=0.5, pointer=False))
    caption_row = 3  # one row above the bottom

    def caption(at: float) -> str:
        return row_text([buf for t, buf in frames if t == pytest.approx(at)][-1], caption_row)

    assert "down" in caption(0.0) and "h" not in caption(0.0)
    assert "down" in caption(0.6) and " hi " in caption(0.6)  # typed characters join in one caption
    assert "down" not in caption(1.5) and " hi " in caption(1.5)  # each fades 1.5 s after its key
    assert caption(2.1).strip() == ""
    assert screens[0].split("\n")[caption_row] == ""  # the pilot reads the frame without the captions
