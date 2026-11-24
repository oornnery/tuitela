"""The monitor's screen: one panel per metric, each with the chart that suits it, over the process table.

    CPU       total over time as a braille line; each core as a bar colored by load
    memory    one stacked bar (used, cache, free), the used share over time, swap as its own bar
    network   received and sent as two lines on one chart, with the current rates
    disks     a usage bar per mount, read and write rates as sparklines
    system    load average with its trend, uptime, temperatures as bars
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
    Input,
    LineChart,
    Node,
    Panel,
    Progress,
    Row,
    Sparkline,
    Table,
    Text,
    Wrap,
)

KB = 1024
WIDE, MEDIUM = 100, 80  # columns: six panels three a row; four panels two a row; CPU and memory alone
CHART_ROWS = 5
CORE_ROWS = 8  # cores a column holds before the panel adds a column
DISK_ROWS = 4  # mounts shown on the dashboard
WARM, HOT = 0.6, 0.85  # load levels: green below WARM, yellow below HOT, red above
TEMP_WARM, TEMP_HOT, TEMP_TOP = 60.0, 80.0, 100.0  # °C
TREND = 0.1  # the 1-minute load is "rising" when it is 10% above the 15-minute one
LABEL = 4  # columns of a core number
ARC = 16  # columns of an arc gauge (the share right now, beside the history)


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


def cpu_panel(m: Monitor, height: int) -> Panel:
    now = latest(m.cpu)
    chart = (LineChart([m.cpu], colors=("$primary",), minimum=0, maximum=1, labels=False, height=height)
             if len(m.cpu) > 1 else waiting())
    mean = sum(m.cpu) / len(m.cpu) if m.cpu else 0.0
    seconds = len(m.cpu) * INTERVALS[m.interval]
    caption = Text((f"{now:.0%}", f"bold {level(now)}"), (f" busy · average {mean:.0%} over {seconds:.0f}s", "$muted"),
                   wrap=False)
    return Panel(Row(Gauge(now, label="cpu", style=level(now), width=ARC), chart, gap=2), caption, title="CPU")


def cores_panel(m: Monitor) -> Panel:
    if not m.cores:
        return Panel(waiting(), title="cores")
    columns = core_layout(len(m.cores))[0]
    bars = [bar_row(str(i), v, f"{v:4.0%}", label_width=len(str(len(m.cores)))) for i, v in enumerate(m.cores)]
    return Panel(Grid(*bars, columns=columns, gap=(0, 2)), title=f"cores · {len(m.cores)}")


# ---------------------------------------------------------------- memory


def legend(memory: Memory) -> Node:
    parts = (("used", memory.used, "$primary"), ("cache", memory.cache, "$secondary"), ("free", memory.free, "$border"))
    return Wrap(*(Text(("■ ", color), f"{name} {human(size)}", wrap=False) for name, size, color in parts), gap=2)


def memory_panel(m: Monitor) -> Panel:
    s = m.last
    if s is None or not s.memory.total:
        return Panel(waiting(), title="memory")
    mem = s.memory
    stacked = Progress(mem.used / mem.total, style="$primary", stack=((mem.cache / mem.total, "$secondary"),))
    swap = (bar_row("swap", mem.swap_used / mem.swap_total, f"{human(mem.swap_used)} of {human(mem.swap_total)}",
                    label_width=LABEL) if mem.swap_total else Text("no swap", style="$muted"))
    used = mem.used / mem.total
    details = Col(stacked, legend(mem), Row(Text("used", style="$muted", width=LABEL),
                                            Sparkline(m.mem, maximum=1, style="$primary", grow=1), gap=1), swap, grow=1)
    return Panel(Row(Gauge(used, label="ram", style=level(used), width=ARC), details, gap=2),
                 title=f"memory · {human(mem.used)} of {human(mem.total)}")


# ---------------------------------------------------------------- network and disks


def network_panel(m: Monitor) -> Panel:
    down, up = latest(m.received), latest(m.sent)
    chart = (LineChart([m.received, m.sent], colors=("$success", "$warning"), minimum=0, labels=False,
                       height=CHART_ROWS - 1) if len(m.received) > 1 else waiting())
    peak = max((*m.received, *m.sent), default=0.0)
    rates = Text(("↓ ", "$success"), (f"{human(down)}/s", "bold"), ("   ↑ ", "$warning"), (f"{human(up)}/s", "bold"),
                 (f"   peak {human(peak)}/s", "$muted"), wrap=False)
    return Panel(chart, rates, title="network")


def mount_row(mount: Mount, width: int) -> Node:
    ratio = mount.used / mount.total
    name = mount.path if len(mount.path) <= width else "…" + mount.path[-width + 1 :]
    return bar_row(name, ratio, f"{ratio:4.0%} of {human(mount.total)}", label_width=width)


def disks_panel(m: Monitor) -> Panel:
    mounts = m.last.mounts[:DISK_ROWS] if m.last else ()
    width = min(12, max((len(x.path) for x in mounts), default=1))
    rates = [Row(Text(name, style="$muted", width=6), Sparkline(values, style=color, grow=1),
                 Text(f"{human(latest(values))}/s", width=11, wrap=False), gap=1)
             for name, values, color in (("read", m.read, "$secondary"), ("write", m.written, "$warning"))]
    shown = [mount_row(x, width) for x in mounts] or [Text("no mounted disks found", style="$muted")]
    details = Col(*shown, *rates, grow=1)
    if not mounts:
        return Panel(details, title="disks")
    main = next((x for x in mounts if x.path == "/"), mounts[0])  # the system disk, else the first one
    arc = Gauge(used_share(main), label="disk", style=level(used_share(main)), width=ARC)
    return Panel(Row(arc, details, gap=2), title="disks")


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
    return bar_row(name, min(1.0, celsius / TEMP_TOP), f"{celsius:3.0f}°C", label_width=10, style=color)


def system_panel(m: Monitor) -> Panel:
    s = m.last
    if s is None:
        return Panel(waiting(), title="system")
    arrow, color = trend(s.load)
    load = Text(("load ", "$muted"), (" ".join(f"{v:.2f}" for v in s.load), "bold"), (f"  {arrow}", color),
                wrap=False)
    temps = [temp_row(name, t) for name, t in s.temps] or [Text("no temperature sensors", style="$muted")]
    running = sum(p.state == "R" for p in s.processes)
    info = Text(("processes ", "$muted"), str(len(s.processes)), ("   running ", "$muted"), str(running), wrap=False)
    busiest = max(len(s.cores), *m.load, 1)  # a load equal to the number of cores fills the line
    return Panel(load, Sparkline(m.load, maximum=busiest, style="$primary"), info, *temps, title="system")


# ---------------------------------------------------------------- layout


def narrow(m: Monitor) -> Node:
    """CPU and memory only, so the process table keeps its room."""
    return Col(cpu_panel(m, CHART_ROWS - 2), memory_panel(m))


def medium(m: Monitor) -> Node:
    return Grid(cpu_panel(m, CHART_ROWS - 1), memory_panel(m), network_panel(m), disks_panel(m), columns=2,
                gap=(0, 1))


def wide(m: Monitor) -> Node:
    height = max(CHART_ROWS, core_layout(len(m.cores))[1] - 1)  # as tall as the cores panel beside it
    panels = (cpu_panel(m, height), cores_panel(m), memory_panel(m), network_panel(m), disks_panel(m), system_panel(m))
    return Grid(*panels, columns=3, gap=(0, 1))


def dashboard(m: Monitor) -> Node:
    """Six panels, three a row, on a wide screen; four, two a row, on a medium one; two on a narrow one."""
    return Fit({0: partial(narrow, m), MEDIUM: partial(medium, m), WIDE: partial(wide, m)})


def processes(m: Monitor) -> Panel:
    filter_bar = (Row(Text("/ ", style="$primary"),
                      Input(m.query, placeholder="filter by name…", on_change=typed, on_submit=done_filtering,
                            on_cancel=clear_filter, grow=1))
                  if m.searching or m.query.value else None)
    table = Table(m.procs, zebra=True, align=ALIGN, empty="no process matches the filter", id="procs", grow=1)
    mode = " · tree" if m.tree else ""
    return Panel(filter_bar, table, title=f"processes · {len(m.procs)} of {len(m.rows)}{mode}", grow=1)


def view(m: Monitor) -> Node:
    s: Sample | None = m.last
    state = "paused" if m.paused else f"every {INTERVALS[m.interval]:g}s"
    return Col(
        Header("monitor", state, right=f"up {duration(s.uptime) if s else '…'}"),
        dashboard(m),
        processes(m),
        Footer(),
    )
