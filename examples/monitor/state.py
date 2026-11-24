"""The monitor's model and what it derives from two readings in a row (rates, usage, the process rows)."""

from __future__ import annotations

import shutil
import time

from monitor.probe import Proc, Sample
from tuitela import Field, Model, TableState

HISTORY = 120
COLUMNS = ("pid", "name", "cpu %", "mem MB", "threads", "state")
ALIGN = ("right", "left", "right", "right", "right", "left")
NAME, CPU, MEM = 1, 2, 3  # column indexes
INTERVALS = (0.5, 1.0, 2.0, 5.0)  # seconds between readings
TICK = INTERVALS[0]  # how often the timer checks whether a reading is due
BY_CPU = (CPU, True)  # the default sort: CPU, descending
BRANCH, LAST_BRANCH, PIPE, GAP = "├ ", "└ ", "│ ", "  "  # tree view prefixes


def history(values: tuple[float, ...], value: float) -> tuple[float, ...]:
    return (*values, value)[-HISTORY:]


def usage(now: tuple[int, int], before: tuple[int, int]) -> float:
    return min(1.0, max(0.0, (now[0] - before[0]) / (now[1] - before[1]))) if now[1] > before[1] else 0.0


def rate(now: int, before: int, seconds: float) -> float:
    return max(0.0, (now - before) / seconds)


class Monitor(Model):
    cpu: tuple[float, ...] = ()  # each history holds the last HISTORY readings
    mem: tuple[float, ...] = ()
    load: tuple[float, ...] = ()
    received: tuple[float, ...] = ()  # bytes per second
    sent: tuple[float, ...] = ()
    read: tuple[float, ...] = ()
    written: tuple[float, ...] = ()
    cores: tuple[float, ...] = ()
    last: Sample | None = None
    before: Sample | None = None  # the reading before `last` (CPU shares are measured between the two)
    at: float = 0.0  # when `last` arrived
    rows: tuple[tuple[str, ...], ...] = ()  # every process; `procs` shows the ones that match the filter
    procs: TableState = TableState(COLUMNS, sort=BY_CPU)
    query: Field = Field()
    searching: bool = False
    ending: tuple[int, int] | None = None  # (pid, signal) the "end process" dialog asks about
    paused: bool = False
    interval: int = 1  # index into INTERVALS
    tree: bool = False  # processes under their parents
    width: int = shutil.get_terminal_size().columns

    @property
    def due(self) -> bool:
        return time.monotonic() - self.at >= INTERVALS[self.interval] - TICK / 2

    @property
    def flat(self) -> bool:
        return not self.tree

    def proc(self, pid: int) -> Proc | None:
        return next((p for p in self.last.processes if p.pid == pid), None) if self.last else None


# ---------------------------------------------------------------- readings


def with_sample(m: Monitor, s: Sample, now: float) -> Monitor:
    """Add a reading: every history grows by one, rates are per second since the previous reading."""
    last = m.last
    seconds = max(now - m.at, 1e-6)
    if last is None:
        return filtered(m.set(last=s, at=now, rows=process_rows(m.tree, s, None)))
    return filtered(m.set(
        cpu=history(m.cpu, usage(s.cpu, last.cpu)),
        mem=history(m.mem, s.memory.used / s.memory.total if s.memory.total else 0.0),
        load=history(m.load, s.load[0]),
        received=history(m.received, rate(s.net[0], last.net[0], seconds)),
        sent=history(m.sent, rate(s.net[1], last.net[1], seconds)),
        read=history(m.read, rate(s.disk_io[0], last.disk_io[0], seconds)),
        written=history(m.written, rate(s.disk_io[1], last.disk_io[1], seconds)),
        cores=tuple(usage(c, b) for c, b in zip(s.cores, last.cores, strict=False)),
        last=s, before=last, at=now, rows=process_rows(m.tree, s, last)))


def cpu_shares(s: Sample, last: Sample | None) -> dict[int, float]:
    """Share of one core each process used since the last reading."""
    before = {p.pid: p.ticks for p in last.processes} if last else {}
    total = (s.cpu[1] - last.cpu[1]) / max(1, len(s.cores)) if last else 0
    return {p.pid: (p.ticks - before[p.pid]) / total if total > 0 and p.pid in before else 0.0 for p in s.processes}


def process_rows(tree: bool, s: Sample, last: Sample | None) -> tuple[tuple[str, ...], ...]:
    shares = cpu_shares(s, last)
    procs = in_tree(s.processes, shares) if tree else [(p, "") for p in s.processes]
    return tuple((str(p.pid), prefix + p.name, f"{shares[p.pid] * 100:.1f}", str(p.rss_mb), str(p.threads), p.state)
                 for p, prefix in procs)


def in_tree(procs: tuple[Proc, ...], shares: dict[int, float]) -> list[tuple[Proc, str]]:
    """Parents first, each followed by its children (busiest first), with tree lines before the name."""
    by_pid = {p.pid: p for p in procs}
    children: dict[int, list[Proc]] = {}
    for pid in sorted(by_pid, key=shares.__getitem__, reverse=True):
        p = by_pid[pid]
        children.setdefault(p.ppid if p.ppid in by_pid else 0, []).append(p)
    out: list[tuple[Proc, str]] = []
    walk(children, 0, "", out)
    return out


def walk(children: dict[int, list[Proc]], pid: int, indent: str, out: list[tuple[Proc, str]]) -> None:
    kids = children.get(pid, [])
    for i, p in enumerate(kids):
        last = i == len(kids) - 1
        out.append((p, indent + (LAST_BRANCH if last else BRANCH) if pid else ""))
        walk(children, p.pid, (indent + (GAP if last else PIPE)) if pid else "", out)


def filtered(m: Monitor) -> Monitor:
    """The table shows the rows whose name holds the filter text (in the tree, with their parents)."""
    text = m.query.value.lower()
    rows = tuple(r for r in m.rows if text in r[NAME].lower())
    if m.tree and text:
        rows = with_parents(m, rows)
    return m.set(procs=m.procs.with_rows(rows))


def with_parents(m: Monitor, matches: tuple[tuple[str, ...], ...]) -> tuple[tuple[str, ...], ...]:
    procs = {p.pid: p for p in m.last.processes} if m.last else {}
    keep = set()
    for r in matches:
        pid = int(r[0])
        while pid in procs and pid not in keep:
            keep.add(pid)
            pid = procs[pid].ppid
    return tuple(r for r in m.rows if int(r[0]) in keep)
