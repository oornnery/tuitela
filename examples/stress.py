"""Stress: every load at once, with the frame meter on screen.

    uv run python examples/stress.py

A 100 000-row table scrolling by itself, a log fed by a worker thread with thousands of lines a second, four
charts moving at 60 fps and a long Markdown document scrolling, all on one screen. The header shows the
App's frame meter (`App(meter=True)` + `FrameMeter`): frame time, frames, messages and kB written per second.
Each load turns on and off with a key; the keys answer at once under every load.

Shows: `@update.every(1/60, when=...)` driving several views from one tick, `work(...)` with `on_progress`
streaming lines, `cancel`, `LogState`, a big `TableState`, `Viewport(Markdown(...), offset)`, LineChart,
BarChart, Sparkline, Gauge and the meter.
"""

from __future__ import annotations

import math
import time

from tuitela import (
    App,
    BarChart,
    Footer,
    Gauge,
    Grid,
    Header,
    Key,
    LineChart,
    Log,
    LogState,
    Markdown,
    Model,
    Panel,
    Sparkline,
    Table,
    TableState,
    Text,
    Update,
    Viewport,
    cancel,
    col,
    row,
    work,
)
from tuitela.widgets.feedback.meter import FrameMeter

FPS = 60
ROWS = 100_000
COLUMNS = ("id", "host", "region", "latency", "status")
REGIONS = ("us-east", "eu-west", "sa-east", "ap-south")
TABLE_STEP = 1  # rows the table moves each tick
LOG_RATES = (1_000, 5_000, 20_000)  # lines a second the worker sends
LOG_PAUSE = 0.005  # seconds the worker sleeps when no line is due
LOG_BATCH_MAX = 1_000  # lines in one message at most (a worker that fell behind catches up in steps)
LOG_LEVEL_RUN = 400  # lines in a row with the same level
LOG_KEPT = 2_000
LOG_LEVELS = ("info", "info", "info", "debug", "warning", "success", "error")
HISTORY = 120  # points in the line chart
BARS = ("cpu", "mem", "disk", "net", "gpu", "io")
DOC_SECTIONS = 120
DOC_STEP = 1  # lines the document scrolls each tick
LOADS = ("table", "log", "charts", "doc")

TABLE_ROWS = tuple(
    (str(i), f"node-{i:06d}", REGIONS[i % len(REGIONS)], f"{(i * 37) % 250} ms", "down" if i % 97 == 0 else "up")
    for i in range(ROWS)
)

SECTION = """## Section {n}

A paragraph of *markdown* that wraps at the width of the panel, with `inline code`, **bold** words and a
[link](https://example.com). The document has {total} sections like this one.

- frames are built from the model each time
- only the cells that changed reach the terminal

```python
def section_{n}(x):
    return x * {n}  # highlighted code
```
"""
DOC = "\n".join(SECTION.format(n=i, total=DOC_SECTIONS) for i in range(DOC_SECTIONS))
DOC_LINES = DOC.count("\n")


class Stress(Model):
    table: TableState = TableState(COLUMNS, TABLE_ROWS)
    log: LogState = LogState(max_lines=LOG_KEPT)
    on: frozenset = frozenset(LOADS)
    tick: int = 0  # frames animated so far: the charts are drawn from it
    doc_offset: int = 0
    rate: int = 1  # index into LOG_RATES
    lines: int = 0  # lines received since the start

    @property
    def animating(self) -> bool:
        return bool(self.on - {"log"})

    def toggled(self, load: str) -> Stress:
        return self.set(on=self.on ^ {load})


update = Update()


# ---------------------------------------------------------------- the 60 fps tick


@update.every(1 / FPS, when="animating")
def tick(m: Stress) -> Stress:
    table = m.table.move(TABLE_STEP) if m.table.index < ROWS - 1 else m.table.to(0)
    doc = (m.doc_offset + DOC_STEP) % DOC_LINES
    return m.set(tick=m.tick + 1, table=table if "table" in m.on else m.table,
                 doc_offset=doc if "doc" in m.on else m.doc_offset)


# ---------------------------------------------------------------- the log worker


def produce(rate: int):
    """A generator run in a thread: every few ms, the lines due at `rate` lines a second, as one batch (one
    message for many lines: the log copies its lines once per batch, not once per line)."""

    def batches():
        sent, start = 0, time.monotonic()
        while True:
            due = int((time.monotonic() - start) * rate)
            if due > sent:
                count = min(due - sent, LOG_BATCH_MAX)
                yield sent, count
                sent += count
            else:
                time.sleep(LOG_PAUSE)

    return batches


def log_line(n: int) -> str:
    return f"request {n:>9,} · node-{n % ROWS:06d} answered in {n % 250:>3} ms"


def got_lines(m: Stress, batch: tuple[int, int]) -> Stress:
    first, count = batch
    level = LOG_LEVELS[first // LOG_LEVEL_RUN % len(LOG_LEVELS)]
    text = "\n".join(log_line(n) for n in range(first, first + count))
    return m.set(log=m.log.write(text, level), lines=m.lines + count)


def start_log(m: Stress):
    return work(produce(LOG_RATES[m.rate]), on_progress=got_lines, name="log")


# ---------------------------------------------------------------- keys


@update.key("1", "2", "3", "4", help="toggle a load")
def toggle(m: Stress, key: Key):
    load = LOADS[int(key.name) - 1]
    new = m.toggled(load)
    if load != "log":
        return new
    return new, (start_log(new) if "log" in new.on else cancel("log"))


@update.key("a", help="all on/off")
def toggle_all(m: Stress):
    if m.on == frozenset(LOADS):
        return m.set(on=frozenset()), cancel("log")
    new = m.set(on=frozenset(LOADS))
    return (new, start_log(new)) if "log" not in m.on else new


@update.key("+", "-", help="log rate")
def change_rate(m: Stress, key: Key):
    step = 1 if key.name == "+" else -1
    new = m.set(rate=min(len(LOG_RATES) - 1, max(0, m.rate + step)))
    if new.rate == m.rate or "log" not in m.on:
        return new
    return new, start_log(new)  # the job replaces the running one (same name)


# ---------------------------------------------------------------- view


def state(m: Stress, load: str) -> str:
    return "on" if load in m.on else "off"


def wave(t: float, shift: float) -> float:
    return 0.5 + 0.45 * math.sin(t * 0.08 + shift) * math.cos(t * 0.013 + shift / 2)


def charts(m: Stress) -> Grid:
    t = m.tick
    series = [[wave(t - HISTORY + i, s) for i in range(HISTORY)] for s in (0.0, 2.1, 4.2)]
    bars = [(name, round(wave(t, i * 1.3), 2)) for i, name in enumerate(BARS)]
    spark = [wave(t - HISTORY + i, 5.0) for i in range(HISTORY)]
    return Grid(
        LineChart(series, colors=("$primary", "$secondary", "$success"), minimum=0, maximum=1, height=8),
        col(BarChart(bars, maximum=1, style="$warning"), Sparkline(spark, maximum=1, style="$success")),
        Gauge(wave(t, 1.0), label="load", style="$primary"),
        Gauge(wave(t, 3.0), label="queue", style="$error"),
        columns=4, gap=1,
    )


def left(m: Stress):
    rate = LOG_RATES[m.rate]
    return col(
        Panel(Table(m.table, zebra=True, grow=1),
              title=f"1 · table · {ROWS:,} rows · row {m.table.index + 1:,} · {state(m, 'table')}", grow=1),
        Panel(Log(m.log, grow=1),
              title=f"2 · log · {rate:,} lines/s · {m.lines:,} received · {state(m, 'log')}", grow=1),
        grow=1,
    )


def right(m: Stress):
    return col(
        Panel(charts(m), title=f"3 · charts · {FPS} fps · {state(m, 'charts')}"),
        Panel(Viewport(Markdown(DOC), m.doc_offset, grow=1),
              title=f"4 · markdown · {DOC_SECTIONS} sections · line {m.doc_offset} · {state(m, 'doc')}", grow=1),
        grow=1,
    )


def view(m: Stress):
    return col(
        Header("stress", "every load at once", right=FrameMeter()),
        row(left(m), right(m), gap=1, grow=1),
        Text("the loads turn on and off with 1-4 (a: all); the meter above should stay green", style="$muted"),
        Footer(),
    )


def main() -> None:
    App(Stress(), update, view, init=start_log(Stress()), meter=True, border="square").run()


if __name__ == "__main__":
    main()
