"""Measures the cost per frame: building the view + layout + render + diff.

Scenario 1: a table with 5 thousand rows on a 160x50 screen, with the selection moving
one row per frame (the typical case of scrolling a list).

Scenario 2: a 120x40 form with many small widgets (fields, checkboxes,
switches, buttons) and wrapped text; the focus moves one field per frame
and the focused field gets a new letter.

Scenario 3: a 120x40 page of wrapped paragraphs (the same text every frame, only a counter changes).

Scenario 4: a 160x50 Viewport over ~2000 lines of mixed content (a long chat log), scrolling one
line per frame.

    uv run python bench.py           # human-readable result
    uv run python bench.py --json    # machine-readable result (both scenarios)
"""

import argparse
import json
import time

from tuitela import Button, Checkbox, Grid, Input, Panel, Switch, Table, Text, Viewport, col, diff, render, row, spacer

W, H, FRAMES = 160, 50, 300
ROWS = [
    [f"route-{i:05d}", f"10.0.{i % 255}.{i % 7}", f"{(i * 37) % 100}%", "ok" if i % 9 else "high"] for i in range(5000)
]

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
        Panel(Table(["route", "ip", "load", "status"], ROWS, selected=sel, zebra=True), title="routes", grow=1),
        Text("footer", style="$muted"),
    )


def form_view(frame: int):
    focus = frame % FORM_FIELDS
    fields = [
        col(
            Text(f"field {i:02d}", style="$muted"),
            Input("x" * ((frame + i) % 20), focused=i == focus, placeholder="empty"),
        )
        for i in range(FORM_FIELDS)
    ]
    toggles = [
        Checkbox(f"option {i}", i % 2 == frame % 2) if i % 2 else Switch(i % 3 == 0, f"notice {i}")
        for i in range(FORM_TOGGLES)
    ]
    return col(
        row(Text("form", style="bold $primary"), spacer(), Text(f"focus {focus}")),
        Panel(Grid(*fields, columns=FORM_COLUMNS, gap=1), title="data"),
        Panel(Grid(*toggles, columns=FORM_TOGGLES // 2), title="options"),
        Panel(Text(LOREM * 4, style="$muted"), title="help", grow=1),
        row(spacer(), Button("Cancel"), Button("Save", variant="primary", focused=focus == 0), gap=2),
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


def measure(build, width: int, height: int, frames: int) -> dict:
    """Runs `frames` frames and returns the average times (the first, full one is left out)."""
    prev = None
    t_render = t_diff = 0.0
    total_bytes = 0
    for f in range(frames):
        t0 = time.perf_counter()
        buf = render(build(f), width, height)
        t1 = time.perf_counter()
        out = diff(prev, buf)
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
    if args.json:
        results = {"table": {**table, "rows": len(ROWS)}, "form": {**form, "fields": FORM_FIELDS},
                   "text": {**text, "paragraphs": PARAGRAPHS}, "viewport": {**log, "messages": LOG_MESSAGES}}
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


if __name__ == "__main__":
    main()
