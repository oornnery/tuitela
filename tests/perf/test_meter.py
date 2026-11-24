"""TUITELA_PROFILE=1: the App times each frame and prints a summary on exit."""

from tuitela import App, Model, Text, Update
from tuitela.render.meter import PHASES, Meter, profiling


class Count(Model):
    n: int = 0


def make_app() -> App:
    update = Update()

    @update.key("+")
    def inc(m: Count) -> Count:
        return m.set(n=m.n + 1)

    return App(Count(), update, lambda m: Text(f"n={m.n}"))


async def press_three(pilot) -> None:
    await pilot.press("+", "+", "+")


def test_profile_flag_reads_the_environment():
    assert profiling({"TUITELA_PROFILE": "1"})
    assert not profiling({"TUITELA_PROFILE": "0"})
    assert not profiling({})


def test_profiled_app_prints_a_summary_on_exit(monkeypatch, capsys):
    monkeypatch.setenv("TUITELA_PROFILE", "1")
    app = make_app()
    assert app.run(autopilot=press_three, headless=True, size=(20, 3)).n == 3
    report = capsys.readouterr().err
    assert report.startswith("tuitela profile: ")
    for phase in (*PHASES, "total", "messages"):
        assert f"\n{phase}" in report
    frames = app._meter.frames
    assert len(frames) >= 2 and all(f["render"] > 0 for f in frames)


def test_unprofiled_app_keeps_no_meter(monkeypatch, capsys):
    monkeypatch.delenv("TUITELA_PROFILE", raising=False)
    app = make_app()
    app.run(autopilot=press_three, headless=True, size=(20, 3))
    assert app._meter is None
    assert capsys.readouterr().err == ""


def test_meter_report_counts_frames_and_messages():
    meter = Meter()
    for messages in (1, 3):
        meter.start()
        meter.lap("view")
        meter.frame(messages)
    assert meter.report().splitlines()[0] == "tuitela profile: 2 frames, 4 messages"
    assert Meter().report() == "tuitela profile: 0 frames, 0 messages\n"
