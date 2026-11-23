"""Monitor do sistema: CPU, memória e processos, com gráficos ao vivo.

    uv run python examples/monitor.py

Mostra: um cmd numa thread lendo /proc a cada segundo, LineChart, Sparkline, Progress, Table
ordenável e Grid. Fora do Linux (sem /proc) os números são simulados.
"""

from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass
from pathlib import Path

from tela import (
    App,
    Click,
    Footer,
    Grid,
    Header,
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
    every,
    quit,
    row,
)

HISTORY = 120
TOP = 40
COLUMNS = ("pid", "nome", "mem MB", "threads")
PROC = Path("/proc")
KB = 1024


@dataclass(frozen=True)
class Sample:
    """Uma leitura do sistema (chega como mensagem)."""

    cpu_times: tuple[int, int]  # (ocupado, total) acumulados
    mem_used: float  # 0..1
    mem_total_gb: float
    load: float
    processes: tuple[tuple[str, str, str, str], ...]


@dataclass(frozen=True)
class Refresh:
    pass


def read_proc() -> Sample:
    cpu = [int(v) for v in (PROC / "stat").read_text().split("\n", 1)[0].split()[1:8]]
    info = dict(line.split(":", 1) for line in (PROC / "meminfo").read_text().splitlines() if ":" in line)
    total, free = int(info["MemTotal"].split()[0]), int(info["MemAvailable"].split()[0])
    processes = []
    for entry in PROC.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            status = dict(line.split(":", 1) for line in (entry / "status").read_text().splitlines() if ":" in line)
        except OSError:
            continue  # o processo terminou no meio da leitura
        rss = int(status.get("VmRSS", "0 kB").split()[0]) // KB
        processes.append((entry.name, status.get("Name", "?").strip(), f"{rss}", status.get("Threads", "?").strip()))
    return Sample((sum(cpu) - cpu[3] - cpu[4], sum(cpu)), 1 - free / total, total / KB / KB, os.getloadavg()[0],
                  tuple(processes))


def fake_sample() -> Sample:
    """Sem /proc (macOS, Windows): números de mentira, só para o exemplo rodar."""
    t = time.monotonic()
    busy = int(t * 40 + math.sin(t / 3) * 30)
    names = ("python", "shell", "editor", "navegador", "banco")
    return Sample((busy, int(t * 100)), 0.5 + math.sin(t / 7) * 0.2, 16.0, 1 + math.sin(t / 5),
                  tuple((str(100 + i), n, str(80 + i * 37), str(1 + i)) for i, n in enumerate(names)))


def sample() -> Sample:
    """Cmd: roda numa thread, então ler arquivos não trava a tela."""
    try:
        return read_proc()
    except (OSError, KeyError, ValueError, IndexError):
        return fake_sample()


class Monitor(Model):
    cpu: tuple[float, ...] = ()
    mem: tuple[float, ...] = ()
    last: tuple[int, int] | None = None
    mem_total_gb: float = 0.0
    load: float = 0.0
    processes: tuple[tuple[str, str, str, str], ...] = ()
    row: Selection = Selection()
    sort: tuple[int, bool] = (2, True)  # memória, decrescente


update = Update()


@update.on(Refresh)
def refresh(m: Monitor):
    return m, sample


@update.on(Sample)
def on_sample(m: Monitor, s: Sample) -> Monitor:
    usage = 0.0
    if m.last is not None and s.cpu_times[1] > m.last[1]:
        usage = (s.cpu_times[0] - m.last[0]) / (s.cpu_times[1] - m.last[1])
    return m.set(cpu=(m.cpu + (min(1.0, max(0.0, usage)),))[-HISTORY:], mem=(m.mem + (s.mem_used,))[-HISTORY:],
                 last=s.cpu_times, mem_total_gb=s.mem_total_gb, load=s.load, processes=s.processes,
                 row=m.row.resize(min(TOP, len(s.processes))))


def sorted_processes(m: Monitor) -> list[tuple[str, str, str, str]]:
    column, desc = m.sort

    def key(process: tuple[str, str, str, str]):
        value = process[column]
        return (0, int(value), "") if value.isdigit() else (1, 0, value.lower())  # números antes de texto

    return sorted(m.processes, key=key, reverse=desc)[:TOP]


@update.key("up", "k", "down", "j", "pgup", "pgdn", "home", "end", help="move")
def move(m: Monitor, key: Key) -> Monitor:
    return m.set(row=m.row.handle(key))


@update.key("s", help="ordena por outra coluna")
def sort_next(m: Monitor) -> Monitor:
    return m.set(sort=((m.sort[0] + 1) % len(COLUMNS), m.sort[0] + 1 != 1))


@update.on(Click, target=("procs", "header", int))
def click_header(m: Monitor, msg: Click) -> Monitor:
    column = msg.target[2]
    return m.set(sort=(column, not m.sort[1] if m.sort[0] == column else column != 1))


@update.on(Click, target=("procs", int))
def click_row(m: Monitor, msg: Click) -> Monitor:
    return m.set(row=m.row.to(msg.target[1]))


update.key("q", help="sai")(quit)


def gauge(title: str, value: float, history: tuple[float, ...], color: str, detail: str) -> Panel:
    return Panel(row(Text(f"{value:.0%}", style=f"bold {color}", width=6), Progress(value, style=color, grow=1)),
                 Sparkline(history, maximum=1, style=color), Text(detail, style="$muted"), title=title)


def view(m: Monitor):
    cpu, mem = (m.cpu[-1] if m.cpu else 0.0), (m.mem[-1] if m.mem else 0.0)
    chart = (LineChart([m.cpu, m.mem], colors=("$primary", "$secondary"), minimum=0, maximum=1, height=7)
             if len(m.cpu) > 1 else Text("coletando…", style="$muted"))
    return col(
        Header("monitor", "sistema ao vivo", right=f"carga {m.load:.2f} · {len(m.processes)} processos"),
        Grid(gauge("CPU", cpu, m.cpu, "$primary", f"{os.cpu_count()} núcleos"),
             gauge("Memória", mem, m.mem, "$secondary", f"{mem * m.mem_total_gb:.1f} de {m.mem_total_gb:.1f} GB"),
             columns=2, gap=1),
        Panel(chart, title="CPU (azul) e memória (roxo), últimos 2 minutos"),
        Panel(Table(COLUMNS, sorted_processes(m), m.row.index, zebra=True, sorted_by=m.sort, id="procs"),
              title=f"processos (os {TOP} maiores)", focused=True, grow=1),
        Footer(update, model=m),
        gap=1,
    )


if __name__ == "__main__":
    App(Monitor(), update, view, init=sample, subscriptions=lambda m: [every(1, Refresh())], theme_key="ctrl+t",
        border="square").run()
