"""Workers, the autopilot (headless runs), recording and frame capture."""

import asyncio
import json
import time
from functools import partial

import pytest

from tuitela import (
    App,
    Click,
    Footer,
    Header,
    Key,
    Model,
    Press,
    Text,
    Update,
    cancel,
    col,
    quit,
    work,
)
from tuitela.testing import Tester


class Jobs(Model):
    log: tuple = ()
    count: int = 0


def steps():
    yield from range(3)
    return "end"


def boom():
    raise RuntimeError("broken")


async def slow():
    await asyncio.sleep(30)


def endless():
    while True:
        time.sleep(0.01)
        yield "tick"


def logged(name: str, kind: str, m: Jobs, value=None) -> Jobs:
    """A worker callback: logs (kind, job name, value)."""
    return m.set(log=(*m.log, (kind, name, value)))


def job(fn, name: str):
    """A job whose every callback logs what it was told."""
    return work(fn, name=name, on_progress=partial(logged, name, "progress"), on_done=partial(logged, name, "done"),
                on_error=partial(logged, name, "failed"), on_cancel=partial(logged, name, "cancelled"))


def make_update() -> Update:
    update = Update()
    update.key("s")(lambda m: (m, job(steps, "steps")))
    update.key("b")(lambda m: (m, job(boom, "boom")))
    update.key("l")(lambda m: (m, job(slow, "slow")))
    update.key("e")(lambda m: (m, job(endless, "endless")))
    update.key("x")(lambda m: (m, [cancel("slow"), cancel("endless")]))
    update.key("+")(lambda m: m.set(count=m.count + 1))
    update.key("q")(quit)
    return update


def view(m: Jobs):
    return col(Text(f"count {m.count}", id="count"), Text(f"{len(m.log)} messages"))


def test_worker_reports_progress_result_and_failure_without_stopping_the_app():
    async def script(pilot):
        await pilot.press("s", "b")
        await pilot.wait_for("5 messages")

    final = App(Jobs(), make_update(), view).run(autopilot=script, headless=True)
    assert [e for e in final.log if e[1] == "steps"] == [
        ("progress", "steps", 0), ("progress", "steps", 1), ("progress", "steps", 2), ("done", "steps", "end")]
    assert ("failed", "boom", "RuntimeError: broken") in final.log


def test_worker_cancel_stops_async_and_generator_jobs_and_restart_replaces_quietly():
    async def script(pilot):
        await pilot.press("l", "l", "e")  # the second "l" replaces the first without a message
        await pilot.wait_for("messages")
        await pilot.press("x")
        await pilot.wait_for("count 0")
        await pilot.pause(0.1)

    final = App(Jobs(), make_update(), view).run(autopilot=script, headless=True)
    cancelled = [name for kind, name, _ in final.log if kind == "cancelled"]
    assert sorted(cancelled) == ["endless", "slow"]
    assert not any(kind == "done" for kind, _, _ in final.log)


def test_autopilot_clicks_types_and_takes_screenshots(tmp_path):
    update = make_update()
    update.on(Key)(lambda m, key: m.set(count=m.count + 10) if key.name == "z" else None)
    shots = []

    async def script(pilot):
        await pilot.press("+", "+")
        await pilot.type("zz")
        await pilot.wait_for("count 22")
        await pilot.click("count")
        shots.append(pilot.screenshot(tmp_path / "frame.svg").read_text())
        shots.append(pilot.screenshot(tmp_path / "frame.txt").read_text())
        shots.append(pilot.screenshot(tmp_path / "frame.ans").read_text())
        with pytest.raises(TimeoutError, match="never"):
            await pilot.wait_for("never", timeout=0.05)

    final = App(Jobs(), update, view).run(autopilot=script, headless=True, size=(40, 5))
    assert final.count == 22
    assert shots[0].startswith("<svg") and shots[1].startswith("count 22") and "\x1b[" in shots[2]


def test_autopilot_error_is_raised_by_run_and_headless_needs_a_script():
    async def script(pilot):
        raise AssertionError("workflow failed")

    with pytest.raises(AssertionError, match="workflow failed"):
        App(Jobs(), make_update(), view).run(autopilot=script, headless=True)
    with pytest.raises(ValueError, match="autopilot"):
        App(Jobs(), make_update(), view).run(headless=True)


def test_recording_writes_an_asciicast(tmp_path):
    cast = tmp_path / "session.cast"

    async def script(pilot):
        await pilot.press("+")

    App(Jobs(), make_update(), view, record=cast).run(autopilot=script, headless=True, size=(30, 4))
    lines = [json.loads(line) for line in cast.read_text().splitlines()]
    assert lines[0]["version"] == 2 and (lines[0]["width"], lines[0]["height"]) == (30, 4)
    assert all(kind == "o" for _, kind, _ in lines[1:]) and "count 0" in lines[1][2]
    assert len(lines) == 3 and "1" in lines[2][2]  # the second frame only repaints the changed cell


def test_tester_runs_cmds_and_workers_inline_when_asked():
    async def later():
        return Key("+")

    update = make_update()
    update.key("c")(lambda m: (m, [later, lambda: Key("+")]))
    t = Tester(App(Jobs(), update, view), (40, 5), cmds=True)
    t.press("c", "s")
    assert t.model.count == 2 and t.model.log[-1] == ("done", "steps", "end")
    assert Tester(App(Jobs(), update, view), (40, 5)).press("c", "s").model == Jobs()  # default: cmds do not run
    t.hover("count").scroll(1, "count").paste("x").resize(20, 3)
    assert len(t.screen().split("\n")) == 3


def test_clicking_a_shortcut_in_the_footer_presses_its_key():
    update = make_update()
    update.key("up", "k", help="more")(lambda m: m.set(count=m.count + 5))
    t = Tester(App(Jobs(), update, lambda m: col(view(m), Footer([("↑/k", "more"), ("+", "one"), ("q", "quit")]))),
               (50, 6))
    plus = next(r for target, r in t.app._last.regions if target == Press("+"))
    up = next(r for target, r in t.app._last.regions if target == Press("up"))
    t.send(Click(plus.x, plus.y)).send(Click(up.x + 1, up.y))
    assert t.model.count == 6
    quit_at = next(r for target, r in t.app._last.regions if target == Press("q"))
    t.send(Click(quit_at.x, quit_at.y))
    assert not t.running


def test_header_clock_asks_for_a_redraw_and_the_app_draws_without_messages():
    frames = []

    def clock_view(m: Jobs):
        frames.append(1)
        return Header("app", clock=True)

    async def script(pilot):
        assert pilot.app._last.refresh == 1.0 and ":" in pilot.screen().split("\n")[0][-8:]
        before = len(frames)
        await pilot.pause(1.15)  # no message was sent: only the clock asks for the new frame
        assert len(frames) > before

    App(Jobs(), make_update(), clock_view).run(autopilot=script, headless=True, size=(40, 3))
    assert Tester(App(Jobs(), make_update(), lambda m: Header("app")), (40, 3)).app._last.refresh is None
