"""System monitor: CPU (total and per core), memory, disk, network and processes, live.

    uv run python examples/monitor.py

Shows: a cmd in a thread reading /proc on a timer, LineChart, Sparkline, Progress, Grid, a sortable
and filterable Table, a confirm dialog before ending a process, and a pause switch that stops the timer.
Outside Linux (no /proc) the numbers are simulated.
"""

from __future__ import annotations

import math
import os
import shutil
import signal
import time
from dataclasses import dataclass
from pathlib import Path

from tuitela import (
    App,
    Click,
    Confirmed,
    Field,
    Footer,
    Grid,
    Header,
    Input,
    Key,
    LineChart,
    Model,
    Panel,
    Progress,
    Selection,
    Sparkline,
    Table,
    Text,
    Update,
    col,
    confirm,
    every,
    quit,
    row,
    toast,
)

HISTORY = 120
TOP = 60
COLUMNS = ("pid", "name", "cpu %", "mem MB", "threads", "state")
ALIGN = ("right", "left", "right", "right", "right", "left")
NAME, CPU, MEM = 1, 2, 3  # column indexes
PROC = Path("/proc")
KB = 1024
INTERVALS = (0.5, 1.0, 2.0, 5.0)  # seconds between readings
STAT_AFTER_NAME = 2  # /proc/<pid>/stat: fields after "(name)" start at the state
UTIME, STIME = 11, 12  # positions of utime and stime among those fields


@dataclass(frozen=True)
class Proc:
    pid: int
    name: str
    rss_mb: int
    threads: int
    ticks: int  # CPU time used so far (utime + stime), in clock ticks
    state: str


@dataclass(frozen=True)
class Sample:
    """One reading of the system (arrives as a message)."""

    cpu: tuple[int, int]  # accumulated (busy, total)
    cores: tuple[tuple[int, int], ...]  # the same, per core
    mem_used: float  # 0..1
    mem_total_gb: float
    load: tuple[float, float, float]
    net: tuple[int, int]  # accumulated bytes (received, sent)
    disk: tuple[float, float]  # (used 0..1, total GB)
    uptime: float  # seconds
    processes: tuple[Proc, ...]


@dataclass(frozen=True)
class Refresh:
    pass


def _busy_total(fields: list[str]) -> tuple[int, int]:
    values = [int(v) for v in fields[:7]]
    return sum(values) - values[3] - values[4], sum(values)  # idle and iowait are not busy


def _read_process(entry: Path) -> Proc | None:
    try:
        stat = (entry / "stat").read_text()
        status = dict(line.split(":", 1) for line in (entry / "status").read_text().splitlines() if ":" in line)
    except OSError:
        return None  # the process ended in the middle of the read
    name = stat[stat.index("(") + 1 : stat.rindex(")")]
    rest = stat[stat.rindex(")") + STAT_AFTER_NAME :].split()
    rss = int(status.get("VmRSS", "0 kB").split()[0]) // KB
    return Proc(int(entry.name), name, rss, int(status.get("Threads", "1").strip() or 1),
                int(rest[UTIME]) + int(rest[STIME]), rest[0])


def _network() -> tuple[int, int]:
    received = sent = 0
    for line in (PROC / "net" / "dev").read_text().splitlines()[2:]:
        name, _, numbers = line.partition(":")
        if name.strip() != "lo":
            values = numbers.split()
            received, sent = received + int(values[0]), sent + int(values[8])
    return received, sent


def read_proc() -> Sample:
    lines = (PROC / "stat").read_text().splitlines()
    cores = tuple(_busy_total(line.split()[1:]) for line in lines[1:] if line.startswith("cpu"))
    info = dict(line.split(":", 1) for line in (PROC / "meminfo").read_text().splitlines() if ":" in line)
    total, free = int(info["MemTotal"].split()[0]), int(info["MemAvailable"].split()[0])
    disk = shutil.disk_usage("/")
    found = (_read_process(entry) for entry in PROC.iterdir() if entry.name.isdigit())
    return Sample(_busy_total(lines[0].split()[1:]), cores, 1 - free / total, total / KB / KB, os.getloadavg(),
                  _network(), (disk.used / disk.total, disk.total / KB**3),
                  float((PROC / "uptime").read_text().split()[0]), tuple(p for p in found if p is not None))


def fake_sample() -> Sample:
    """No /proc (macOS, Windows): fake numbers, just so the example runs."""
    t = time.monotonic()
    busy, total = int(t * 40 + math.sin(t / 3) * 30), int(t * 100)
    names = ("python", "shell", "editor", "browser", "database")
    processes = tuple(Proc(100 + i, n, 80 + i * 37, 1 + i, int(t * (i + 1) * 3), "S") for i, n in enumerate(names))
    cores = tuple((int(busy * (0.6 + i * 0.2)), total) for i in range(4))
    return Sample((busy, total), cores, 0.5 + math.sin(t / 7) * 0.2, 16.0, (1.2, 1.0, 0.8),
                  (int(t * 90_000), int(t * 20_000)), (0.42, 512.0), t, processes)


def sample() -> Sample:
    """Cmd: runs in a thread, so reading files does not block the screen."""
    try:
        return read_proc()
    except (OSError, KeyError, ValueError, IndexError):
        return fake_sample()


class Monitor(Model):
    cpu: tuple[float, ...] = ()
    mem: tuple[float, ...] = ()
    received: tuple[float, ...] = ()  # bytes per second
    sent: tuple[float, ...] = ()
    cores: tuple[float, ...] = ()
    last: Sample | None = None
    at: float = 0.0  # when `last` arrived
    rows: tuple[tuple[str, ...], ...] = ()
    row: Selection = Selection()
    sort: tuple[int, bool] = (CPU, True)  # CPU, descending
    query: Field = Field()
    searching: bool = False
    paused: bool = False
    interval: int = 1  # index into INTERVALS

    @property
    def shown(self) -> list[tuple[str, ...]]:
        """The rows that match the filter, sorted, limited to TOP."""
        column, desc = self.sort
        text = self.query.value.lower()
        rows = [r for r in self.rows if text in r[NAME].lower()]

        def key(r: tuple[str, ...]):
            value = r[column]
            try:
                return (0, float(value), "")  # numbers before text
            except ValueError:
                return (1, 0.0, value.lower())

        return sorted(rows, key=key, reverse=desc)[:TOP]


def usage(now: tuple[int, int], before: tuple[int, int]) -> float:
    return min(1.0, max(0.0, (now[0] - before[0]) / (now[1] - before[1]))) if now[1] > before[1] else 0.0


def process_rows(s: Sample, last: Sample | None) -> tuple[tuple[str, ...], ...]:
    """One table row per process; CPU % is the share of one core used since the last reading."""
    before = {p.pid: p.ticks for p in last.processes} if last else {}
    total = (s.cpu[1] - last.cpu[1]) / max(1, len(s.cores)) if last else 0
    rows = []
    for p in s.processes:
        used = (p.ticks - before[p.pid]) / total if total > 0 and p.pid in before else 0.0
        rows.append((str(p.pid), p.name, f"{used * 100:.1f}", str(p.rss_mb), str(p.threads), p.state))
    return tuple(rows)


update = Update()


@update.on(Refresh)
def refresh(m: Monitor):
    return m, sample


@update.on(Sample)
def on_sample(m: Monitor, s: Sample) -> Monitor:
    last, now = m.last, time.monotonic()
    seconds = max(now - m.at, 1e-6)
    rates = ((s.net[0] - last.net[0]) / seconds, (s.net[1] - last.net[1]) / seconds) if last else (0.0, 0.0)
    cores = tuple(usage(c, b) for c, b in zip(s.cores, last.cores, strict=False)) if last else ()
    rows = process_rows(s, last)
    fresh = m.set(cpu=(*m.cpu, usage(s.cpu, last.cpu) if last else 0.0)[-HISTORY:],
                  mem=(*m.mem, s.mem_used)[-HISTORY:], received=(*m.received, max(0.0, rates[0]))[-HISTORY:],
                  sent=(*m.sent, max(0.0, rates[1]))[-HISTORY:], cores=cores, last=s, at=now, rows=rows)
    return fresh.set(row=m.row.resize(len(fresh.shown)))


# ---------------------------------------------------------------- filter


@update.on(Key, when=lambda m: m.searching)
def typing(m: Monitor, key: Key) -> Monitor:
    if key.name in ("enter", "esc"):
        m = m.set(searching=False, query=m.query if key.name == "enter" else Field())
    else:
        m = m.set(query=m.query.handle(key))
    return m.set(row=m.row.resize(len(m.shown)))


@update.key("/", help="filter")
def start_search(m: Monitor) -> Monitor:
    return m.set(searching=True)


# ---------------------------------------------------------------- table


@update.key("up", "k", "down", "j", "pgup", "pgdn", "home", "end", help="move")
def move(m: Monitor, key: Key) -> Monitor:
    return m.set(row=m.row.handle(key))


@update.key("s", help="sort")
def sort_next(m: Monitor) -> Monitor:
    column = (m.sort[0] + 1) % len(COLUMNS)
    return m.set(sort=(column, column not in (NAME, len(COLUMNS) - 1)))  # text columns start ascending


@update.on(Click, target=("procs", "header", int))
def click_header(m: Monitor, msg: Click) -> Monitor:
    column = msg.target[2]
    return m.set(sort=(column, not m.sort[1] if m.sort[0] == column else column != NAME))


@update.on(Click, target=("procs", int))
def click_row(m: Monitor, msg: Click) -> Monitor:
    return m.set(row=m.row.to(msg.target[1]))


@update.key("x", help="end process")
def ask_end(m: Monitor):
    rows = m.shown
    if not rows:
        return m
    pid, name = rows[min(m.row.index, len(rows) - 1)][:2]
    return m, confirm(f"End {name} (pid {pid})? It receives SIGTERM.", title="End process", yes="End",
                      danger=True, tag=("end", int(pid)))


@update.on(Confirmed, tag=("end", int))
def end_process(m: Monitor, msg: Confirmed):
    pid = msg.tag[1]
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError as e:
        return m, toast(f"pid {pid}: {e.strerror or e}", "error", "Could not end")
    return m, toast(f"SIGTERM sent to pid {pid}", "success")


# ---------------------------------------------------------------- timer


@update.key("p", help="pause")
def pause(m: Monitor) -> Monitor:
    return m.set(paused=not m.paused)


@update.key("+", "-", help="interval")
def change_interval(m: Monitor, key: Key) -> Monitor:
    step = 1 if key.name == "+" else -1
    return m.set(interval=min(len(INTERVALS) - 1, max(0, m.interval + step)))


update.key("q", help="quit")(quit)


def subscriptions(m: Monitor):
    return [] if m.paused else [every(INTERVALS[m.interval], Refresh())]


# ---------------------------------------------------------------- view


def human(n: float) -> str:
    """1536 -> "1.5 KB"."""
    for unit in ("B", "KB", "MB", "GB"):
        if n < KB:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= KB
    return f"{n:.1f} TB"


def duration(seconds: float) -> str:
    days, rest = divmod(int(seconds), 86_400)
    hours, minutes = divmod(rest // 60, 60)
    return f"{days}d {hours:02}:{minutes:02}" if days else f"{hours:02}:{minutes:02}"


def gauge(title: str, value: float, history: tuple[float, ...], color: str, detail: str) -> Panel:
    return Panel(row(Text(f"{value:.0%}", style=f"bold {color}", width=6), Progress(value, style=color, grow=1)),
                 Sparkline(history, maximum=1, style=color), Text(detail, style="$muted", wrap=False), title=title)


def network(m: Monitor) -> Panel:
    down, up = (m.received[-1] if m.received else 0.0), (m.sent[-1] if m.sent else 0.0)
    return Panel(row(Text("↓ ", style="$success"), Text(f"{human(down)}/s", style="bold", width=12),
                     Sparkline(m.received, style="$success", grow=1)),
                 row(Text("↑ ", style="$warning"), Text(f"{human(up)}/s", style="bold", width=12),
                     Sparkline(m.sent, style="$warning", grow=1)),
                 Text("all interfaces except loopback", style="$muted", wrap=False), title="Network")


def gauges(m: Monitor) -> Grid:
    s = m.last
    cpu, mem = (m.cpu[-1] if m.cpu else 0.0), (m.mem[-1] if m.mem else 0.0)
    total = s.mem_total_gb if s else 0.0
    disk = s.disk if s else (0.0, 0.0)
    cores = row(Text(f"{len(m.cores) or os.cpu_count()} cores ", style="$muted"),
                Sparkline(m.cores, maximum=1, style="$primary"))
    return Grid(
        Panel(row(Text(f"{cpu:.0%}", style="bold $primary", width=6), Progress(cpu, style="$primary", grow=1)),
              Sparkline(m.cpu, maximum=1, style="$primary"), cores, title="CPU"),
        gauge("Memory", mem, m.mem, "$secondary", f"{mem * total:.1f} of {total:.1f} GB"),
        gauge("Disk /", disk[0], (), "$warning", f"{disk[0] * disk[1]:.0f} of {disk[1]:.0f} GB"),
        network(m),
        columns=4, gap=1,
    )


def processes(m: Monitor) -> Panel:
    rows = m.shown
    filter_bar = (row(Text("/ ", style="$primary"), Input(m.query, placeholder="filter by name…",
                                                         focused=m.searching, grow=1))
                  if m.searching or m.query.value else None)
    table = (Table(COLUMNS, rows, min(m.row.index, max(0, len(rows) - 1)), zebra=True, sorted_by=m.sort,
                   align=ALIGN, id="procs", grow=1)
             if rows else Text("no process matches the filter", style="$muted"))
    title = f"processes · {len(rows)} of {len(m.rows)}"
    return Panel(*(n for n in (filter_bar, table) if n is not None), title=title, focused=True, grow=1)


def view(m: Monitor):
    s = m.last
    load = " ".join(f"{v:.2f}" for v in s.load) if s else "…"
    state = "paused" if m.paused else f"every {INTERVALS[m.interval]:g}s"
    chart = (LineChart([m.cpu, m.mem], colors=("$primary", "$secondary"), minimum=0, maximum=1, height=6)
             if len(m.cpu) > 1 else Text("collecting…", style="$muted"))
    return col(
        Header("monitor", state, right=f"up {duration(s.uptime) if s else '…'} · load {load}"),
        gauges(m),
        Panel(chart, title="CPU and memory, recent history"),
        processes(m),
        Footer(update, model=m),
        gap=1,
    )


if __name__ == "__main__":
    App(Monitor(), update, view, init=sample, subscriptions=subscriptions, theme_key="ctrl+t",
        border="square").run()
