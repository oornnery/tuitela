"""`Log(levels=...)`: only the lines of those levels are shown; the state keeps them all."""

from tuitela import Log, LogState, render_to_string


def test_levels_filter_the_lines_shown():
    log = LogState().write("connected").write("disk almost full", level="warning").write("crash", level="error")
    shown = render_to_string(Log(log, levels={"warning", "error"}), 30, 5)
    assert "disk almost full" in shown and "crash" in shown and "connected" not in shown
    assert len(log) == 3
    assert "connected" in render_to_string(Log(log), 30, 5)
