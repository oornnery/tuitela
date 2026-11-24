"""The examples start, respond to keys and draw (without a terminal)."""

import importlib.util
import sys
from pathlib import Path

from tuitela import App
from tuitela.testing import Tester

EXAMPLES = Path(__file__).parents[2] / "examples"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"example_{name}", EXAMPLES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_pomodoro_counts_down_and_switches_to_break():
    p = load("pomodoro")
    t = Tester(App(p.Pomodoro(), p.update, p.view), (80, 24))
    assert "█" in t.screen() and p.update.timers(t.model) == []  # big clock on screen, stopped: no timer
    t.press("left", " ")  # the focused Slider takes ←; space is the app's shortcut
    assert t.model.minutes == 24 and t.model.running and len(p.update.timers(t.model)) == 1
    t.tick()
    assert t.model.left == 24 * 60 - 1
    t.app.model = t.model.set(left=1)
    t.tick()
    assert t.model.resting and t.model.done == 1 and "time for a break" in t.toasts[-1]
    assert "break" in t.screen()
    t.press("right")  # the length is locked during the break
    assert t.model.minutes == 24


def test_explorer_browses_filters_and_copies(tmp_path, monkeypatch):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hi')\n")
    (tmp_path / "README.md").write_text("# Title\n")
    e = load("explorer")
    monkeypatch.setattr(e, "ROOT", tmp_path)
    t = Tester(App(e.start(), e.update, e.view), (100, 24), cmds=True)  # cmds: the search index scan
    assert "src/" in t.screen() and "README.md" in t.screen()
    t.press("enter", "down")
    assert "main.py" in t.screen() and "print" in t.screen()  # opened the folder and shows the preview
    t.press("c")
    assert t.app.copied == str(tmp_path / "src" / "main.py")
    t.press("/").type("read").press("enter")
    assert "main.py" not in t.screen().split("files")[1].split("README")[0]


def test_monitor_shows_usage_filters_sorts_and_pauses():
    m = load("monitor")
    t = Tester(App(m.Monitor(), m.update, m.view), (130, 38))

    def reading(busy: int, total: int, ticks: int):
        procs = (m.Proc(1, "init", 12, 1, 0, "S"), m.Proc(7, "python", 300, 4, ticks, "R"))
        return m.Sample((busy, total), ((busy, total), (0, total)), 0.5, 16.0, (1.2, 1.0, 0.8), (total * 10, total),
                        (0.25, 100.0), 3725.0, procs)

    t.send(reading(10, 100, 0)).send(reading(60, 200, 25))
    screen = t.screen()
    assert t.model.cpu[-1] == 0.5 and t.model.cores == (0.5, 0.0)
    assert "python" in screen and "50%" in screen and "up 01:02" in screen and "25 of 100 GB" in screen
    assert t.model.procs.shown(0)[1] == "python" and t.model.procs.shown(0)[2] == "50.0"  # 25 ticks of 50 per core
    assert t.focus == ("procs",)
    t.press("s")
    assert t.model.procs.sort == (3, True)
    t.press("/", *"ini", "enter")
    assert [r[1] for r in t.model.procs.rows] == ["init"] and "1 of 2" in t.screen() and t.focus == ("procs",)
    t.press("x")
    assert "End init (pid 1)?" in t.screen() and t.model.ending == 1
    t.press("esc")
    assert len(m.update.timers(t.model)) == 1 and not t.model.due  # a reading just arrived
    t.app.model = t.model.set(at=0.0)
    assert t.model.due
    t.press("p")
    assert m.update.timers(t.model) == [] and "paused" in t.screen()
    t.press("p", "+")
    assert t.model.interval == 2 and "every 2s" in t.screen()
    assert isinstance(m.sample(), m.Sample) and m.human(1536) == "1.5 KB"


def test_counter_keys_buttons_and_footer():
    c = load("counter")
    t = Tester(App(c.Counter(), c.view, keys={"+": c.inc, "-": c.dec}), (40, 12))
    t.press("+", "+", "-")
    assert t.model.count == 1 and "+ add" in t.screen() and "- subtract" in t.screen()
    t.press("enter")  # the focused button: "−"
    t.press("tab", " ")  # the "+" button
    assert t.model.count == 1
    t.press("q")
    assert not t.running
