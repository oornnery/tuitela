"""Monitor example: reading /proc and /sys (and surviving missing files), the panels, the process table."""

import dataclasses
import importlib
import sys
from pathlib import Path

import pytest

from tuitela import App
from tuitela.testing import Tester

EXAMPLES = Path(__file__).parents[2] / "examples"
if str(EXAMPLES) not in sys.path:
    sys.path.insert(0, str(EXAMPLES))
probe = importlib.import_module("monitor.probe")
state = importlib.import_module("monitor.state")
monitor_update = importlib.import_module("monitor.update")
monitor_view = importlib.import_module("monitor.view")

GB = 1024**3
STAT = "cpu  10 0 10 70 10 0 0 0\ncpu0 5 0 5 35 5 0 0 0\ncpu1 5 0 5 35 5 0 0 0\nintr 1\n"
MEMINFO = ("MemTotal: 16384 kB\nMemFree: 4096 kB\nBuffers: 1024 kB\nCached: 2048 kB\nSReclaimable: 1024 kB\n"
           "SwapTotal: 2048 kB\nSwapFree: 1024 kB\n")
NET = "Inter-|\n face |\n    lo: 999 0 0 0 0 0 0 0 999 0\n  eth0: 1000 0 0 0 0 0 0 0 300 0\n"
DISKSTATS = "   8 0 sda 1 0 4 0 2 0 8 0\n   7 0 loop0 1 0 99 0 1 0 99 0\n   8 1 sda1 1 0 4 0 2 0 8 0\n"


@pytest.fixture
def fake_system(tmp_path, monkeypatch):
    proc, sys_dir = tmp_path / "proc", tmp_path / "sys"
    (proc / "net").mkdir(parents=True)
    (proc / "42").mkdir()
    (proc / "stat").write_text(STAT)
    (proc / "meminfo").write_text(MEMINFO)
    (proc / "net" / "dev").write_text(NET)
    (proc / "diskstats").write_text(DISKSTATS)
    (proc / "mounts").write_text(f"/dev/sda1 {tmp_path} ext4 rw 0 0\nproc /proc proc rw 0 0\n")
    (proc / "uptime").write_text("3725.5 100.0\n")
    (proc / "42" / "stat").write_text("42 (my app) S 1 0 0 0 0 0 0 0 0 0 30 12 0 0\n")
    (proc / "42" / "status").write_text("Name: my app\nVmRSS: 2048 kB\nThreads: 3\n")
    for name in ("sda", "loop0"):
        (sys_dir / "block" / name).mkdir(parents=True)
    hwmon = sys_dir / "class" / "hwmon" / "hwmon0"
    hwmon.mkdir(parents=True)
    (hwmon / "name").write_text("coretemp\n")
    (hwmon / "temp1_input").write_text("54000\n")
    (hwmon / "temp1_label").write_text("Package\n")
    monkeypatch.setattr(probe, "PROC", proc)
    monkeypatch.setattr(probe, "SYS", sys_dir)
    return proc, sys_dir


def test_reads_every_metric_from_proc_and_sys(fake_system, tmp_path):
    s = probe.read_proc()
    assert s.cpu == (20, 100) and s.cores == ((10, 50), (10, 50))
    assert s.memory == probe.Memory(16 * 1024**2, 8 * 1024**2, 4 * 1024**2, 4 * 1024**2, 2 * 1024**2, 1024**2)
    assert s.net == (1000, 300)  # loopback left out
    assert s.disk_io == (4 * 512, 8 * 512)  # whole disks only: not the loop device, not the partition
    assert [m.path for m in s.mounts] == [str(tmp_path)]
    assert s.temps == (("Package", 54.0),) and s.uptime == 3725.5
    assert s.processes == (probe.Proc(42, 1, "my app", 2, 3, 42, "S"),)


def test_missing_files_give_empty_values_instead_of_failing(fake_system):
    proc, sys_dir = fake_system
    for name in ("meminfo", "diskstats", "mounts", "uptime"):
        (proc / name).unlink()
    (sys_dir / "class" / "hwmon" / "hwmon0" / "temp1_input").unlink()
    (proc / "42" / "status").unlink()  # the process ended in the middle of the read
    s = probe.read_proc()
    assert s.memory == probe.Memory() and s.disk_io == (0, 0) and s.temps == () and s.processes == ()
    assert s.uptime == 0.0 and [m.path for m in s.mounts] == ["/"]  # the root disk, when /proc/mounts is gone


def test_without_proc_the_numbers_are_simulated(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "PROC", tmp_path / "nothing")
    s = probe.sample()
    assert len(s.cores) == 4 and s.memory.total > 0 and s.processes


def reading(busy: int, total: int, ticks: int) -> probe.Sample:
    procs = (probe.Proc(1, 0, "init", 12, 1, 0, "S"), probe.Proc(7, 1, "python", 300, 4, ticks, "R"),
             probe.Proc(9, 7, "worker", 40, 1, 0, "S"))
    memory = probe.Memory(16 * GB, 4 * GB, 4 * GB, 8 * GB, 2 * GB, GB // 2)
    return probe.Sample((busy, total), ((busy, total), (0, total)), memory, (1.2, 1.0, 0.8), (total * 10, total),
                        (total * 100, total * 50), (probe.Mount("/", 25 * GB, 100 * GB),), (("Package", 91.0),),
                        3725.0, procs)


@pytest.fixture
def running():
    t = Tester(App(state.Monitor(), monitor_update.update, monitor_view.view), (140, 50))
    t.send(reading(10, 100, 0)).send(reading(60, 200, 25))
    return t


def test_every_panel_shows_its_metric(running):
    t = running
    screen = t.screen()
    assert t.model.cpu[-1] == 0.5 and t.model.cores == (0.5, 0.0)
    assert "cpu 50%" in screen and "cores · 2" in screen
    assert "─ memory ─" in screen and "─ 4.0 GB of 16.0 GB ─" in screen  # the title and, below, the subtitle
    assert "■ cache 4.0 GB" in screen and "512.0 MB of 2.0 GB" in screen
    assert "25% of 100.0 GB" in screen and "Package" in screen and "91°C" in screen
    assert "load 1.20 1.00 0.80" in screen and "▲ rising" in screen and "up 01:02" in screen
    assert "python" in screen and t.focus == ("procs",)


def test_layout_follows_the_width(running):
    t = running
    t.resize(90, 50)
    assert "network" in t.screen() and "system" not in t.screen() and "cores ·" not in t.screen()
    t.resize(70, 50)
    assert "CPU" in t.screen() and "network" not in t.screen() and "python" in t.screen()


def busy_system(cores: int) -> state.Monitor:
    """The model after three readings with the widest numbers each panel has to show."""
    memory = probe.Memory(128 * GB, 101 * GB, 20 * GB, 7 * GB, 16 * GB, 15 * GB)
    mounts = (probe.Mount("/", 999 * GB, 1000 * GB), probe.Mount("/backup", 25 * GB, 100 * GB))
    s = probe.Sample((0, 0), ((0, 0),) * cores, memory, (12.5, 24.25, 10.0), (0, 0), (0, 0), mounts,
                         (("Package id 0", 100.0),), 0.0, ())
    m = state.with_sample(state.Monitor(), s, 0.0)
    for i in (1, 2):
        ticks, sent = (100 * i, 100 * i), 1000 * 1024 * i  # 1000 KB in each second between two readings
        m = state.with_sample(m, dataclasses.replace(s, cpu=ticks, cores=(ticks,) * cores, net=(sent, sent),
                                                     disk_io=(sent, sent)), float(i))
    return m


@pytest.mark.parametrize(("width", "cores"), [(58, 4), (80, 4), (100, 4), (100, 16), (100, 64), (120, 32), (140, 8),
                                              (180, 128)])
def test_no_number_is_cut_at_any_width(width, cores):
    screen = Tester(App(busy_system(cores), monitor_update.update, monitor_view.view), (width, 40)).screen()
    panels = screen.split("─ processes")[0]
    assert "used 101.0 GB" in panels and "15.0 GB of 16.0 GB" in panels and "79%" in panels
    if width >= monitor_view.MEDIUM:
        assert "100% of 1000.0 GB" in panels and "/backup" in panels
        assert panels.count("1000.0 KB/s") == 5  # received, sent and their peak, read, written
    if width >= monitor_view.WIDE:
        assert "load 12.50 24.25 10.00" in panels and "▼" not in panels and "▲ rising" in panels
        assert "Package id 0" in panels and "100°C" in panels
    assert "…" not in panels


def test_many_cores_become_blocks_and_name_the_busiest(running):
    m = busy_system(64).set(cores=(0.9, *(0.1,) * 63))
    screen = Tester(App(m, monitor_update.update, monitor_view.view), (100, 30)).screen()
    assert "busiest core 0 90%" in screen and "48" in screen


def test_the_footer_keeps_help_and_quit_and_follows_the_filter(running):
    t = running
    t.resize(60, 24)
    last = t.screen().rstrip().splitlines()[-1]
    assert "/ filter" in last and last.endswith("? help · q quit")
    t.press("/")
    assert "enter keep the filter · esc clear it" in t.screen()


def test_sort_filter_and_pause(running):
    t = running
    assert t.model.procs.shown(0)[1] == "python" and t.model.procs.shown(0)[2] == "50.0"  # 25 of 50 ticks a core
    t.press("s")
    assert t.model.procs.sort == (3, True)
    t.press("/", *"ini", "enter")
    assert [r[1] for r in t.model.procs.rows] == ["init"] and "1 of 3" in t.screen() and t.focus == ("procs",)
    t.press("/", "esc")
    assert len(t.model.procs) == 3
    assert len(monitor_update.update.timers(t.model)) == 1 and not t.model.due  # a reading just arrived
    t.press("p")
    assert monitor_update.update.timers(t.model) == [] and "paused" in t.screen()
    t.press("p", "+")
    assert t.model.interval == 2 and "every 2s" in t.screen()


def test_tree_view_puts_children_under_their_parent(running):
    t = running
    t.press("t")
    assert [r[1] for r in t.model.procs.rows] == ["init", "└ python", "  └ worker"] and "· tree" in t.screen()
    assert t.model.procs.sort is None and t.model.procs.rows[1][2] == "50.0"  # the CPU share survives the switch
    t.press("s")
    assert t.model.procs.sort is None  # no sorting in the tree
    t.press("/", *"work", "enter")
    assert [r[0] for r in t.model.procs.rows] == ["1", "7", "9"]  # the match and its parents
    t.press("/", "esc", "t")
    assert t.model.procs.sort == state.BY_CPU and t.model.procs.rows[1][1] == "python"


def test_end_and_kill_ask_first_and_send_the_signal(running, monkeypatch):
    sent = []
    monkeypatch.setattr(monitor_update.os, "kill", FakeKill(sent))
    t = running
    t.press("x")
    assert "End python (pid 7)?" in t.screen()
    t.press("esc")
    assert sent == []
    t.press("X")
    assert "SIGKILL cannot be caught" in t.screen()
    t.press("y")
    assert sent == [(7, monitor_update.KILL)] and "SIGKILL sent to pid 7" in t.toasts[-1]


def test_a_refused_signal_shows_the_reason(running, monkeypatch):
    monkeypatch.setattr(monitor_update.os, "kill", FakeKill([], PermissionError(1, "Operation not permitted")))
    t = running
    t.press("x", "y")
    assert "Operation not permitted" in t.toasts[-1]


class FakeKill:
    def __init__(self, sent: list, error: OSError | None = None) -> None:
        self.sent, self.error = sent, error

    def __call__(self, pid: int, sig: int) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append((pid, sig))


def test_runs_headless_on_the_real_system_at_any_width():
    t = Tester(App(state.Monitor(), monitor_update.update, monitor_view.view), (140, 42))
    for width in (140, 100, 60):
        t.send(probe.sample()).resize(width, 42)
        assert "─ processes" in t.screen()
    assert monitor_view.human(1536) == "1.5 KB" and monitor_view.duration(90_000) == "1d 01:00"
