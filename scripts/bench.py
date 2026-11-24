"""Measures the cost per frame: building the view + layout + render + diff.

Scenario 1: a table with 5 thousand rows on a 160x50 screen, with the selection moving
one row per frame (the typical case of scrolling a list).

Scenario 2: a 120x40 form with many small widgets (fields, checkboxes,
switches, buttons) and wrapped text; the focus moves one field per frame
and the focused field gets a new letter.

Scenario 3: a 120x40 page of wrapped paragraphs (the same text every frame, only a counter changes).

Scenario 4: a 160x50 Viewport over ~2000 lines of mixed content (a long chat log), scrolling one
line per frame.

Scenario 5: scenario 4 with each message built by `lazy(log_message, i, key=i)`: messages are built once.

Scenario 7 (wheel): a headless App, bursts of 5 wheel notches read together (a fast flick) over an auto
Viewport of ~3000 lines and over the table: frames built per burst and the time from the bytes to the frame.

Scenario 6 (flood): a headless App showing the table while a task sends thousands of messages a second
(a worker or a PTY); keys are pressed during the flood. Frames drawn per second and the time from a key
to the frame that shows it.

    uv run python scripts/bench.py           # human-readable result
    uv run python scripts/bench.py --json    # machine-readable result (both scenarios)
"""

import argparse
import asyncio
import json
import time

from tuitela import (
    App,
    Button,
    Checkbox,
    Grid,
    Input,
    Key,
    Model,
    Panel,
    Switch,
    Table,
    TableState,
    Text,
    Update,
    Viewport,
    col,
    render,
    row,
    spacer,
)
from tuitela.render.buffer import scroll_diff
from tuitela.render.node import lazy

W, H, FRAMES = 160, 50, 300
COLUMNS = ("route", "ip", "load", "status")
ROWS = tuple(
    (f"route-{i:05d}", f"10.0.{i % 255}.{i % 7}", f"{(i * 37) % 100}%", "ok" if i % 9 else "high") for i in range(5000)
)

FORM_W, FORM_H = 120, 40
FORM_FIELDS = 24
FORM_COLUMNS = 3
FORM_TOGGLES = 12
LOREM = (
    "tuitela draws the whole node tree on every message and sends only the cells that changed to the terminal. "
    "This paragraph exists to measure Text line wrapping at a width that is not a multiple of the text. "
)

TEXT_W, TEXT_H = 120, 40
PARAGRAPHS = 40

LOG_W, LOG_H = 160, 50
LOG_MESSAGES = 550  # each message takes ~4 lines with its gap: about 2000 lines in total


def view(sel: int):
    return col(
        row(Text("tuitela bench", style="bold $primary"), spacer(), Text(f"row {sel}")),
        Panel(Table(TableState(COLUMNS, ROWS, sel), zebra=True).pin(True), title="routes", grow=1),
        Text("footer", style="$muted"),
    )


def form_view(frame: int):
    focus = frame % FORM_FIELDS
    fields = [
        col(
            Text(f"field {i:02d}", style="$muted"),
            Input("x" * ((frame + i) % 20), placeholder="empty").pin(i == focus),
        )
        for i in range(FORM_FIELDS)
    ]
    toggles = [
        Checkbox(i % 2 == frame % 2, f"option {i}") if i % 2 else Switch(i % 3 == 0, f"notice {i}")
        for i in range(FORM_TOGGLES)
    ]
    return col(
        row(Text("form", style="bold $primary"), spacer(), Text(f"focus {focus}")),
        Panel(Grid(*fields, columns=FORM_COLUMNS, gap=1), title="data"),
        Panel(Grid(*toggles, columns=FORM_TOGGLES // 2), title="options"),
        Panel(Text(LOREM * 4, style="$muted"), title="help", grow=1),
        row(spacer(), Button("Cancel"), Button("Save", variant="primary").pin(focus == 0), gap=2),
    )


def text_view(frame: int):
    paragraphs = [
        Text(f"{i:02d}. " + LOREM * (1 + i % 3), style="$muted" if i % 2 else None) for i in range(PARAGRAPHS)
    ]
    return col(row(Text("text", style="bold $primary"), spacer(), Text(f"frame {frame}")), *paragraphs, gap=1)


def log_message(i: int):
    who = Text((f"user-{i % 7}", "bold $primary"), f"  {i:04d}", style="$muted")
    body = Text(LOREM[: 40 + (i * 13) % len(LOREM)])
    if i % 10 == 0:
        return Panel(who, body, Text("code block line", style="$secondary"), title="pinned")
    return col(who, body)


def log_view(frame: int):
    return col(
        row(Text("chat", style="bold $primary"), spacer(), Text(f"scroll {frame}")),
        Viewport(col(*(log_message(i) for i in range(LOG_MESSAGES)), gap=1), frame, anchor="bottom", grow=1),
    )


def lazy_log_view(frame: int):
    return col(
        row(Text("chat", style="bold $primary"), spacer(), Text(f"scroll {frame}")),
        Viewport(col(*(lazy(log_message, i, key=i) for i in range(LOG_MESSAGES)), gap=1), frame, anchor="bottom",
                 grow=1),
    )


FLOOD_BURST = 20  # messages sent between two short sleeps: ~10 thousand a second
FLOOD_KEYS = 12
FLOOD_KEY_GAP = 0.15  # seconds between two keys


class Flood(Model):
    lines: int = 0
    keys: int = 0


class Line:
    """A message of the flood (one line of output from a process)."""


def flood_update() -> Update:
    update = Update()

    @update.on(Line)
    def line(m: Flood, _: Line) -> Flood:
        return m.set(lines=m.lines + 1)

    @update.key("k")
    def key(m: Flood) -> Flood:
        return m.set(keys=m.keys + 1)

    return update


async def flood_lines():
    while True:
        for _ in range(FLOOD_BURST):
            yield Line()
        await asyncio.sleep(0.001)


def flood_view(m: Flood):
    return col(Text(f"keys {m.keys}  lines {m.lines}"), view(m.lines % len(ROWS)))


def measure_flood() -> dict:
    """Run the flood and return frames per second, messages per second and key latency (ms)."""
    app = App(Flood(), flood_update(), flood_view, init=flood_lines)
    drawn: list[tuple[float, int]] = []  # (time, keys shown) of each frame
    draw = app._draw

    def timed_draw(term, prev, size):
        buf = draw(term, prev, size)
        drawn.append((time.perf_counter(), app.model.keys))
        return buf

    app._draw = timed_draw
    pressed: list[float] = []

    async def script(pilot) -> None:
        for _ in range(FLOOD_KEYS):
            await asyncio.sleep(FLOOD_KEY_GAP)
            pressed.append(time.perf_counter())
            pilot.app._queue.put_nowait(Key("k"))
        await asyncio.sleep(FLOOD_KEY_GAP)  # the last key reaches the screen before the app quits

    start = time.perf_counter()
    model = app.run(autopilot=script, headless=True, size=(W, H))
    seconds = time.perf_counter() - start
    latency = [next(t for t, k in drawn if k > i) - p for i, p in enumerate(pressed)]
    return {
        "seconds": seconds,
        "fps": len(drawn) / seconds,
        "messages_per_s": model.lines / seconds,
        "key_ms_mean": sum(latency) / len(latency) * 1000,
        "key_ms_max": max(latency) * 1000,
    }


WHEEL_BURST = 5  # notches read in one go
WHEEL_BURSTS = 40
WHEEL_LINES_SHOWN = 3000
WHEEL_DOWN, WHEEL_UP = b"\x1b[<65;20;20M", b"\x1b[<64;20;20M"
WHEEL_TEXT = tuple(Text(f"line {i} " + LOREM[: i % 90]) for i in range(WHEEL_LINES_SHOWN))


class Wheel(Model):
    table: TableState = TableState(COLUMNS, ROWS)


def wheel_viewport(_m: Wheel):
    return Viewport(col(*WHEEL_TEXT))


def wheel_table(m: Wheel):
    return Table(m.table)


def measure_wheel(view_fn) -> dict:
    """Feed bursts of wheel notches; frames built per burst, ms from the bytes to the frame, bytes per burst."""
    app = App(Wheel(), view_fn)
    built = []
    frame = app.frame

    def counted(size):
        built.append(size)
        return frame(size)

    app.frame = counted
    took: list[float] = []
    written = [0]

    async def script(pilot) -> None:
        await pilot.pause()
        built.clear()
        term = pilot.app._term
        for b in range(WHEEL_BURSTS):
            n = len(term.output)
            t = time.perf_counter()
            term.feed((WHEEL_DOWN if (b // 10) % 2 == 0 else WHEEL_UP) * WHEEL_BURST)
            await pilot.pause()
            took.append(time.perf_counter() - t)
            written[0] += sum(len(s.encode()) for s in term.output[n:])

    app.run(autopilot=script, headless=True, size=(W, H))
    return {"built_per_burst": len(built) / WHEEL_BURSTS, "ms_per_burst": sum(took) / WHEEL_BURSTS * 1000,
            "bytes_per_burst": written[0] / WHEEL_BURSTS}


def measure(build, width: int, height: int, frames: int) -> dict:
    """Runs `frames` frames and returns the average times (the first, full one is left out)."""
    prev = None
    t_render = t_diff = 0.0
    total_bytes = 0
    for f in range(frames):
        t0 = time.perf_counter()
        buf = render(build(f), width, height)
        t1 = time.perf_counter()
        out = scroll_diff(prev, buf)  # what the App sends (a scrolled area moves in the terminal)
        t2 = time.perf_counter()
        if f:  # skip the first (full) frame
            t_render += t1 - t0
            t_diff += t2 - t1
            total_bytes += len(out.encode())
        prev = buf
    n = frames - 1
    total_ms = (t_render + t_diff) / n * 1000
    return {
        "width": width,
        "height": height,
        "frames": n,
        "render_ms": t_render / n * 1000,
        "diff_ms": t_diff / n * 1000,
        "total_ms": total_ms,
        "fps": 1000 / total_ms,
        "bytes_per_frame": total_bytes / n,
    }


def print_result(r: dict) -> None:
    print(f"  view+layout+render: {r['render_ms']:6.2f} ms/frame")
    print(f"  diff:               {r['diff_ms']:6.2f} ms/frame")
    print(f"  total:              {r['total_ms']:6.2f} ms/frame  (~{r['fps']:.0f} fps)")
    print(f"  average output:     {r['bytes_per_frame']:6.0f} bytes/frame")


def main() -> None:
    parser = argparse.ArgumentParser(description="tuitela cost per frame.")
    parser.add_argument("--json", action="store_true", help="print both scenarios as JSON")
    args = parser.parse_args()
    table = measure(view, W, H, FRAMES)
    form = measure(form_view, FORM_W, FORM_H, FRAMES)
    text = measure(text_view, TEXT_W, TEXT_H, FRAMES)
    log = measure(log_view, LOG_W, LOG_H, FRAMES)
    lazy_log = measure(lazy_log_view, LOG_W, LOG_H, FRAMES)
    flood = measure_flood()
    wheel = {"viewport": measure_wheel(wheel_viewport), "table": measure_wheel(wheel_table)}
    if args.json:
        results = {"table": {**table, "rows": len(ROWS)}, "form": {**form, "fields": FORM_FIELDS},
                   "text": {**text, "paragraphs": PARAGRAPHS}, "viewport": {**log, "messages": LOG_MESSAGES},
                   "viewport_lazy": {**lazy_log, "messages": LOG_MESSAGES},
                   "flood": flood, "wheel": wheel}
        print(json.dumps(results, indent=2))
        return
    print(f"screen {W}x{H}, {len(ROWS)} rows, {table['frames']} frames")
    print_result(table)
    print(f"form {FORM_W}x{FORM_H}, {FORM_FIELDS} fields, {form['frames']} frames")
    print_result(form)
    print(f"text {TEXT_W}x{TEXT_H}, {PARAGRAPHS} paragraphs, {text['frames']} frames")
    print_result(text)
    print(f"viewport {LOG_W}x{LOG_H}, {LOG_MESSAGES} messages, {log['frames']} frames")
    print_result(log)
    print(f"viewport with lazy messages {LOG_W}x{LOG_H}, {LOG_MESSAGES} messages, {lazy_log['frames']} frames")
    print_result(lazy_log)
    print(f"flood {W}x{H}, {flood['messages_per_s']:.0f} messages/s, {FLOOD_KEYS} keys")
    print(f"  frames drawn:       {flood['fps']:6.1f} /s")
    print(f"  key to screen:      {flood['key_ms_mean']:6.2f} ms mean, {flood['key_ms_max']:.2f} ms max")
    for name, r in wheel.items():
        print(f"wheel {W}x{H}, bursts of {WHEEL_BURST} notches over the {name}")
        print(f"  frames built:       {r['built_per_burst']:6.2f} /burst")
        print(f"  bytes to screen:    {r['ms_per_burst']:6.2f} ms/burst, {r['bytes_per_burst']:.0f} bytes/burst")


if __name__ == "__main__":
    main()
