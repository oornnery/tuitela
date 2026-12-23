"""The monitor's screen: one panel per metric, each with the chart that suits it, over the process table.

    CPU       total over time as a braille line; each core as a bar colored by load (many cores: one block each)
    memory    one stacked bar (used, cache, free), the used share over time, swap as its own bar
    network   received and sent as two lines on one chart, with the current rates
    disks     a usage bar per mount, read and write rates as sparklines
    system    load average with its trend, temperatures as bars

A panel gives up its gauge before it cuts a number: each one picks its content by the width it gets (`Fit`).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from functools import partial

from monitor.probe import Memory, Mount, Sample
from monitor.state import ALIGN, INTERVALS, Monitor
from monitor.update import clear_filter, done_filtering, typed
from tuitela import (
    Col,
    Fit,
    Footer,
    Gauge,
    Grid,
    Header,
    Help,
    Input,
    LineChart,
    Panel,
    Progress,
    Row,
    Sparkline,
    Table,
    Text,
    Wrap,
)
from tuitela.widget import Node

KB = 1024
WIDE, MEDIUM, SMALL = 100, 80, 58  # columns: six panels, three a row; four, two a row; CPU and memory side by side
CHART_ROWS = 5
CORE_ROWS = 8  # cores a column holds before the panel adds a column
DISK_ROWS = 4  # mounts shown on the dashboard
WARM, HOT = 0.6, 0.85  # load levels: green below WARM, yellow below HOT, red above
TEMP_WARM, TEMP_HOT, TEMP_TOP = 60.0, 80.0, 100.0  # °C
TREND = 0.1  # the 1-minute load is "rising" when it is 10% above the 15-minute one
LABEL = 4  # columns of a core number
ARC = 16  # columns of an arc gauge (the share right now, beside the history)
MEMORY_ARC, DISK_ARC = 46, 54  # columns inside the panel from which its gauge fits beside the numbers
CORE_CELL = 13  # columns of a core's bar, with its number, its share and the gap to the next one
CORES_A_ROW = 16  # cores in a row of blocks, when there are too many for bars
MOUNT, MOUNT_WIDE = 8, 12  # columns of a mount's path
TEMP_LABEL = 12  # columns of a sensor's name
# the footer's keys: `?` lists all of them, and is always there with the way out
KEYS = (("/", "filter"), ("s", "sort"), ("t", "tree"), ("x", "end"), ("p", "pause"), ("+/-", "interval"))
FILTER_KEYS = (("enter", "keep the filter"), ("esc", "clear it"))
ALWAYS = (("?", "help"), ("q", "quit"))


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


def level(ratio: float) -> str:
    return "$success" if ratio < WARM else "$warning" if ratio < HOT else "$error"


def latest(values: Sequence[float]) -> float:
    return values[-1] if values else 0.0


def waiting() -> Text:
    return Text("collecting…", style="$muted")


def bar_row(label: str, ratio: float, detail: str, *, label_width: int, style: str | None = None) -> Node:
    return Row(Text(label, style="$muted", width=label_width, wrap=False),
               Progress(ratio, style=style or level(ratio), grow=1),
               Text(detail, wrap=False), gap=1)


# ---------------------------------------------------------------- cpu


def core_layout(count: int) -> tuple[int, int]:
    """(columns, rows) of the per-core bars."""
    columns = max(1, math.ceil(count / CORE_ROWS))
    return columns, math.ceil(count / columns)


def cpu_panel(m: Monitor, height: int):
    now = latest(m.cpu)
    if len(m.cpu) < 2:
        yield Panel(Row(Gauge(now, label="cpu", style=level(now), width=ARC), waiting(), gap=2), title="CPU")
        return
    mean, seconds = sum(m.cpu) / len(m.cpu), len(m.cpu) * INTERVALS[m.interval]
    with Panel(title="CPU", subtitle=f"average {mean:.0%} over {seconds:.0f}s"), Row(gap=2):
        yield Gauge(now, label="cpu", style=level(now), width=ARC)
        yield LineChart([m.cpu], colors=("$primary",), minimum=0, maximum=1, labels=False, height=height)


def cores_panel(m: Monitor):
    if not m.cores:
        yield Panel(waiting(), title="cores")
        return
    columns = core_layout(len(m.cores))[0]
    with Panel(title=f"cores · {len(m.cores)}"):
        yield Fit({0: partial(core_blocks, m), (columns - 1) * CORE_CELL: partial(core_bars, m, columns)})


def core_bars(m: Monitor, columns: int) -> Node:
    width = len(str(len(m.cores)))
    return Grid(*(bar_row(str(i), v, f"{v:4.0%}", label_width=width) for i, v in enumerate(m.cores)),
                columns=columns, gap=(0, 2))


def core_blocks(m: Monitor):
    """One block a core, CORES_A_ROW in a row, and the number of the busiest."""
    for first in range(0, len(m.cores), CORES_A_ROW):
        with Row(gap=1):
            yield Text(str(first), style="$muted", width=LABEL)
            yield Sparkline(m.cores[first : first + CORES_A_ROW], maximum=1, style="$primary")
    top = max(m.cores)
    yield Text(("busiest ", "$muted"), f"core {m.cores.index(top)} ", (f"{top:.0%}", f"bold {level(top)}"), wrap=False)


# ---------------------------------------------------------------- memory


def legend(memory: Memory) -> Node:
    parts = (("used", memory.used, "$primary"), ("cache", memory.cache, "$secondary"), ("free", memory.free, "$border"))
    return Wrap(*(Text(("■ ", color), f"{name} {human(size)}", wrap=False) for name, size, color in parts), gap=2)


def memory_panel(m: Monitor):
    s = m.last
    if s is None or not s.memory.total:
        yield Panel(waiting(), title="memory")
        return
    mem = s.memory
    with Panel(title="memory", subtitle=f"{human(mem.used)} of {human(mem.total)}"):
        yield Fit({0: partial(memory_numbers, m, mem), MEMORY_ARC: partial(memory_with_arc, m, mem)})


def memory_with_arc(m: Monitor, mem: Memory):
    used = mem.used / mem.total
    with Row(gap=2):
        yield Gauge(used, label="ram", style=level(used), width=ARC)
        with Col(grow=1):
            yield from memory_numbers(m, mem)


def memory_numbers(m: Monitor, mem: Memory):
    used = mem.used / mem.total
    yield Progress(used, style="$primary", stack=((mem.cache / mem.total, "$secondary"),))
    yield legend(mem)
    with Row(gap=1):
        yield Text("used", style="$muted", width=LABEL)
        yield Sparkline(m.mem, maximum=1, style="$primary", grow=1)
        yield Text(f"{used:4.0%}", wrap=False)
    if mem.swap_total:
        yield bar_row("swap", mem.swap_used / mem.swap_total, f"{human(mem.swap_used)} of {human(mem.swap_total)}",
                      label_width=LABEL)
    else:
        yield Text("no swap", style="$muted")


# ---------------------------------------------------------------- network and disks


def network_panel(m: Monitor):
    down, up = latest(m.received), latest(m.sent)
    peak = max((*m.received, *m.sent), default=0.0)
    with Panel(title="network", subtitle=f"peak {human(peak)}/s"):
        if len(m.received) > 1:
            yield LineChart([m.received, m.sent], colors=("$success", "$warning"), minimum=0, labels=False,
                            height=CHART_ROWS - 1)
        else:
            yield waiting()
        yield Text(("↓ ", "$success"), (f"{human(down)}/s", "bold"), ("  ↑ ", "$warning"), (f"{human(up)}/s", "bold"),
                   wrap=False)


def mount_row(mount: Mount, width: int) -> Node:
    ratio = mount.used / mount.total
    name = mount.path if len(mount.path) <= width else "…" + mount.path[-width + 1 :]
    return bar_row(name, ratio, f"{ratio:4.0%} of {human(mount.total)}", label_width=width)


def disks_panel(m: Monitor):
    with Panel(title="disks"):
        yield Fit({0: partial(disk_numbers, m, MOUNT), DISK_ARC: partial(disks_with_arc, m)})


def disks_with_arc(m: Monitor):
    mounts = m.last.mounts if m.last else ()
    with Row(gap=2):
        if mounts:
            main = next((x for x in mounts if x.path == "/"), mounts[0])  # the system disk, else the first one
            yield Gauge(used_share(main), label="disk", style=level(used_share(main)), width=ARC)
        with Col(grow=1):
            yield from disk_numbers(m, MOUNT_WIDE)


def disk_numbers(m: Monitor, widest: int):
    """A bar per mount (its path cut to `widest` columns), then the read and write rates."""
    mounts = m.last.mounts[:DISK_ROWS] if m.last else ()
    width = min(widest, max((len(x.path) for x in mounts), default=1))
    for mount in mounts:
        yield mount_row(mount, width)
    if not mounts:
        yield Text("no mounted disks found", style="$muted")
    for name, values, color in (("read", m.read, "$secondary"), ("write", m.written, "$warning")):
        with Row(gap=1):
            yield Text(name, style="$muted", width=5)
            yield Sparkline(values, style=color, grow=1)
            yield Text(f"{human(latest(values))}/s", wrap=False)


def used_share(mount: Mount) -> float:
    return mount.used / mount.total


# ---------------------------------------------------------------- system


def trend(load: tuple[float, float, float]) -> tuple[str, str]:
    now, slow = load[0], load[2]
    if now > slow * (1 + TREND):
        return "▲ rising", "$warning"
    if now < slow * (1 - TREND):
        return "▼ falling", "$success"
    return "▶ steady", "$muted"


def temp_row(name: str, celsius: float) -> Node:
    color = "$success" if celsius < TEMP_WARM else "$warning" if celsius < TEMP_HOT else "$error"
    return bar_row(name, min(1.0, celsius / TEMP_TOP), f"{celsius:3.0f}°C", label_width=TEMP_LABEL, style=color)


def system_panel(m: Monitor):
    s = m.last
    if s is None:
        yield Panel(waiting(), title="system")
        return
    arrow, color = trend(s.load)
    running = sum(p.state == "R" for p in s.processes)
    busiest = max(len(s.cores), *m.load, 1)  # a load equal to the number of cores fills the line
    with Panel(title="system"):
        yield Text(("load ", "$muted"), (" ".join(f"{v:.2f}" for v in s.load), "bold"), wrap=False)
        with Row(gap=1):
            yield Text(arrow, style=color, wrap=False)
            yield Sparkline(m.load, maximum=busiest, style="$primary", grow=1)
        yield Text(("processes ", "$muted"), str(len(s.processes)), ("  running ", "$muted"), str(running),
                   wrap=False)
        for name, celsius in s.temps:
            yield temp_row(name, celsius)
        if not s.temps:
            yield Text("no temperature sensors", style="$muted")


# ---------------------------------------------------------------- layout


def narrow(m: Monitor):
    yield from cpu_panel(m, CHART_ROWS - 2)
    yield from memory_panel(m)


def small(m: Monitor):
    """CPU and memory only, so the process table keeps its room."""
    with Grid(columns=2, gap=(0, 1)):
        yield from cpu_panel(m, CHART_ROWS - 1)
        yield from memory_panel(m)


def medium(m: Monitor):
    with Grid(columns=2, gap=(0, 1)):
        yield from cpu_panel(m, CHART_ROWS - 1)
        yield from memory_panel(m)
        yield from network_panel(m)
        yield from disks_panel(m)


def wide(m: Monitor):
    height = max(CHART_ROWS, core_layout(len(m.cores))[1])  # as tall as the cores panel beside it
    with Grid(columns=3, gap=(0, 1)):
        yield from cpu_panel(m, height)
        yield from cores_panel(m)
        yield from memory_panel(m)
        yield from network_panel(m)
        yield from disks_panel(m)
        yield from system_panel(m)


def dashboard(m: Monitor) -> Node:
    """Six panels, three a row, on a wide screen; four, two a row, on a medium one; CPU and memory on a small one."""
    return Fit({0: partial(narrow, m), SMALL: partial(small, m), MEDIUM: partial(medium, m), WIDE: partial(wide, m)})


def processes(m: Monitor):
    title = "processes · tree" if m.tree else "processes"
    with Panel(title=title, subtitle=f"{len(m.procs)} of {len(m.rows)}", grow=1):
        if m.searching or m.query.value:
            with Row():
                yield Text("/ ", style="$primary")
                yield Input(m.query, placeholder="filter by name…", on_change=typed, on_submit=done_filtering,
                            on_cancel=clear_filter, grow=1)
        yield Table(m.procs, zebra=True, align=ALIGN, empty="no process matches the filter", id="procs", grow=1)


def view(m: Monitor):
    s: Sample | None = m.last
    state = "paused" if m.paused else f"every {INTERVALS[m.interval]:g}s"
    yield Header("monitor", state, right=f"up {duration(s.uptime) if s else '…'}")
    yield dashboard(m)
    yield from processes(m)
    yield Footer(FILTER_KEYS if m.searching else KEYS, None if m.searching else Help(ALWAYS, wrap=False))
