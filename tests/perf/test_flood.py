"""Under a flood of messages the App draws at most ~FLOOD_FPS frames a second; keys still draw at once."""

import asyncio
import time

from tuitela import App, Model, Text, Update
from tuitela.core.app import FLOOD_FPS

FLOOD_SECONDS = 0.5
BURST = 20
SLACK = 5  # frames beyond the cap: the first frame, the last one, timer jitter


class Flood(Model):
    lines: int = 0
    keys: int = 0


class Line:
    pass


class Note:
    pass


def make_app(init=None) -> App:
    update = Update()
    update.on(Line)(lambda m, _: m.set(lines=m.lines + 1))
    update.on(Note)(lambda m, _: m.set(lines=m.lines + 1000))
    update.key("k")(lambda m: m.set(keys=m.keys + 1))
    return App(Flood(), update, lambda m: Text(f"keys {m.keys} lines {m.lines}"), init=init)


async def flood_lines():
    while True:
        for _ in range(BURST):
            yield Line()
        await asyncio.sleep(0.001)


def count_frames(app: App) -> list[float]:
    frames: list[float] = []
    draw = app._draw

    def counted(term, prev, size):
        frames.append(time.monotonic())
        return draw(term, prev, size)

    app._draw = counted
    return frames


def test_a_flood_is_drawn_at_most_flood_fps_times_a_second():
    app = make_app(init=flood_lines)
    frames = count_frames(app)
    keys_seen = []

    async def script(pilot) -> None:
        start = time.monotonic()
        while time.monotonic() - start < FLOOD_SECONDS:
            await asyncio.sleep(0.1)
            await pilot.press("k")  # the frame drawn right after the key shows it
            keys_seen.append(f"keys {pilot.model.keys} " in pilot.screen())

    model = app.run(autopilot=script, headless=True, size=(40, 3))
    assert model.lines > FLOOD_SECONDS * 1000  # the flood ran
    assert all(keys_seen) and keys_seen
    seconds = frames[-1] - frames[0]  # the real run: a slow machine takes longer than FLOOD_SECONDS
    assert len(frames) <= seconds * FLOOD_FPS + len(keys_seen) + SLACK


def test_a_single_message_is_drawn_at_once():
    app = make_app()
    seen = []

    async def script(pilot) -> None:
        await pilot.pause()
        pilot.app._queue.put_nowait(Note())
        await asyncio.sleep(1 / FLOOD_FPS / 4)  # well before a held-back frame would be drawn
        seen.append(pilot.screen())

    app.run(autopilot=script, headless=True, size=(40, 3))
    assert "lines 1000" in seen[0]
