"""Reading the system: /proc and /sys on Linux, simulated numbers elsewhere.

Every reader tolerates a missing or odd file (a container without /sys, a kernel without a field): it returns an
empty value instead of failing, so one missing sensor never takes the whole reading down.
"""

from __future__ import annotations

import math
import os
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TypeVar

PROC = Path("/proc")
SYS = Path("/sys")
KB = 1024
SECTOR = 512  # bytes per sector in /proc/diskstats
STAT_AFTER_NAME = 2  # /proc/<pid>/stat: fields after "(name)" start at the state
PPID, UTIME, STIME = 1, 11, 12  # positions among those fields
NET_SENT = 8  # /proc/net/dev: column of the bytes sent (after the name)
DISK_READ, DISK_WRITTEN = 3, 7  # /proc/diskstats: sectors read and written, counted from the name
NOT_DISKS = ("loop", "ram", "zram", "dm-")  # virtual devices (or ones that repeat a disk's numbers)
MAX_MOUNTS = 6
MAX_TEMPS = 6
MILLI = 1000  # /sys temperatures are in millidegrees

T = TypeVar("T")


@dataclass(frozen=True)
class Proc:
    pid: int
    ppid: int
    name: str
    rss_mb: int
    threads: int
    ticks: int  # CPU time used so far (utime + stime), in clock ticks
    state: str


@dataclass(frozen=True)
class Memory:
    """Bytes. `cache` is buffers + page cache (given back when needed); used + cache + free = total."""

    total: int = 0
    used: int = 0
    cache: int = 0
    free: int = 0
    swap_total: int = 0
    swap_used: int = 0


@dataclass(frozen=True)
class Mount:
    path: str
    used: int  # bytes
    total: int


@dataclass(frozen=True)
class Sample:
    """One reading of the system (arrives as a message). Counters are accumulated since boot."""

    cpu: tuple[int, int]  # (busy, total) ticks
    cores: tuple[tuple[int, int], ...]  # the same, per core
    memory: Memory
    load: tuple[float, float, float]
    net: tuple[int, int]  # bytes (received, sent)
    disk_io: tuple[int, int]  # bytes (read, written)
    mounts: tuple[Mount, ...]
    temps: tuple[tuple[str, float], ...]  # (sensor, °C)
    uptime: float  # seconds
    processes: tuple[Proc, ...]


def safe(read: Callable[[], T], default: T) -> T:
    """`read()`, or `default` when the file is missing or not in the expected shape."""
    try:
        return read()
    except (OSError, ValueError, KeyError, IndexError):
        return default


# ---------------------------------------------------------------- cpu and memory


def busy_total(fields: list[str]) -> tuple[int, int]:
    values = [int(v) for v in fields[:7]]
    return sum(values) - values[3] - values[4], sum(values)  # idle and iowait are not busy


def read_cpu() -> tuple[tuple[int, int], tuple[tuple[int, int], ...]]:
    lines = (PROC / "stat").read_text().splitlines()
    cores = tuple(busy_total(line.split()[1:]) for line in lines[1:] if line.startswith("cpu"))
    return busy_total(lines[0].split()[1:]), cores


def read_memory() -> Memory:
    info = {k: int(v.split()[0]) * KB for k, _, v in
            (line.partition(":") for line in (PROC / "meminfo").read_text().splitlines()) if v.strip()}
    total, free = info["MemTotal"], info["MemFree"]
    cache = info.get("Buffers", 0) + info.get("Cached", 0) + info.get("SReclaimable", 0)
    swap = info.get("SwapTotal", 0)
    return Memory(total, max(0, total - free - cache), cache, free, swap, swap - info.get("SwapFree", swap))


# ---------------------------------------------------------------- disks and network


def read_network() -> tuple[int, int]:
    received = sent = 0
    for line in (PROC / "net" / "dev").read_text().splitlines()[2:]:
        name, _, numbers = line.partition(":")
        if name.strip() != "lo":
            values = numbers.split()
            received, sent = received + int(values[0]), sent + int(values[NET_SENT])
    return received, sent


def read_disk_io() -> tuple[int, int]:
    disks = {d for d in os.listdir(SYS / "block") if not d.startswith(NOT_DISKS)}
    read = written = 0
    for line in (PROC / "diskstats").read_text().splitlines():
        fields = line.split()[2:]
        if fields and fields[0] in disks:
            read, written = read + int(fields[DISK_READ]) * SECTOR, written + int(fields[DISK_WRITTEN]) * SECTOR
    return read, written


def unescape(path: str) -> str:
    """/proc/mounts writes a space as \\040."""
    return path.replace("\\040", " ").replace("\\011", "\t")


def read_mounts() -> tuple[Mount, ...]:
    """Mounted block devices (one line per device), up to MAX_MOUNTS."""
    seen, found = set(), []
    for line in (PROC / "mounts").read_text().splitlines():
        device, path = line.split()[:2]
        if not device.startswith("/dev/") or device in seen:
            continue
        seen.add(device)
        usage = safe(partial(shutil.disk_usage, unescape(path)), None)
        if usage is not None and usage.total:
            found.append(Mount(unescape(path), usage.used, usage.total))
    return tuple(found[:MAX_MOUNTS])


def root_mount() -> tuple[Mount, ...]:
    usage = shutil.disk_usage("/")
    return (Mount("/", usage.used, usage.total),)


# ---------------------------------------------------------------- sensors and processes


def read_temps() -> tuple[tuple[str, float], ...]:
    """hwmon sensors (desktops, most laptops), else the thermal zones."""
    found = []
    for sensor in sorted((SYS / "class" / "hwmon").glob("hwmon*")):
        name = safe((sensor / "name").read_text, "sensor").strip()
        for entry in sorted(sensor.glob("temp*_input")):
            label = safe(Path(str(entry).replace("_input", "_label")).read_text, name).strip()
            found.append((label, int(entry.read_text()) / MILLI))
    if not found:
        zones = sorted((SYS / "class" / "thermal").glob("thermal_zone*"))
        found.extend((safe((z / "type").read_text, z.name).strip(), int((z / "temp").read_text()) / MILLI)
                     for z in zones)
    return tuple(found[:MAX_TEMPS])


def read_process(entry: Path) -> Proc | None:
    try:
        stat = (entry / "stat").read_text()
        status = dict(line.split(":", 1) for line in (entry / "status").read_text().splitlines() if ":" in line)
    except OSError:
        return None  # the process ended in the middle of the read
    name = stat[stat.index("(") + 1 : stat.rindex(")")]
    rest = stat[stat.rindex(")") + STAT_AFTER_NAME :].split()
    rss = int(status.get("VmRSS", "0 kB").split()[0]) // KB
    return Proc(int(entry.name), int(rest[PPID]), name, rss, int(status.get("Threads", "1").strip() or 1),
                int(rest[UTIME]) + int(rest[STIME]), rest[0])


def read_processes() -> tuple[Proc, ...]:
    found = (safe(partial(read_process, entry), None) for entry in PROC.iterdir() if entry.name.isdigit())
    return tuple(p for p in found if p is not None)


def read_uptime() -> float:
    return float((PROC / "uptime").read_text().split()[0])


def load_average() -> tuple[float, float, float]:
    if not hasattr(os, "getloadavg"):  # Windows has no load average: `safe` gives the default
        raise OSError("no load average on this system")
    return os.getloadavg()


def read_proc() -> Sample:
    cpu, cores = read_cpu()  # no /proc/stat: not Linux, the caller simulates
    return Sample(cpu, cores, safe(read_memory, Memory()), safe(load_average, (0.0, 0.0, 0.0)),
                  safe(read_network, (0, 0)), safe(read_disk_io, (0, 0)), safe(read_mounts, ()) or safe(root_mount, ()),
                  safe(read_temps, ()), safe(read_uptime, 0.0), safe(read_processes, ()))


def fake_sample() -> Sample:
    """No /proc (macOS, Windows): simulated numbers, so the example still runs."""
    t = time.monotonic()
    busy, total = int(t * 40 + math.sin(t / 3) * 30), int(t * 100)
    names = ("python", "shell", "editor", "browser", "database")
    processes = tuple(Proc(100 + i, 1 if i else 0, n, 80 + i * 37, 1 + i, int(t * (i + 1) * 3), "S")
                      for i, n in enumerate(names))
    cores = tuple((int(busy * (0.6 + i * 0.2)), total) for i in range(4))
    gb = KB**3
    used = int((6 + math.sin(t / 7) * 2) * gb)
    memory = Memory(16 * gb, used, 4 * gb, 12 * gb - used, 2 * gb, gb // 4)
    return Sample((busy, total), cores, memory, safe(load_average, (1.2, 1.0, 0.8)), (int(t * 90_000), int(t * 20_000)),
                  (int(t * 400_000), int(t * 150_000)), safe(root_mount, ()), (("cpu", 48 + math.sin(t) * 6),), t,
                  processes)


def sample() -> Sample:
    """Cmd: runs in a thread, so reading files does not block the screen."""
    try:
        return read_proc()
    except (OSError, ValueError, KeyError, IndexError):
        return fake_sample()
