"""The monitor's keys, timer and callbacks."""

from __future__ import annotations

import os
import signal
import time

from monitor.probe import Sample, sample
from monitor.state import BY_CPU, COLUMNS, CPU, INTERVALS, NAME, TICK, Monitor, filtered, process_rows, with_sample
from tuitela import Field, Key, Resize, Update, confirm, focus, toast

KILL = getattr(signal, "SIGKILL", signal.SIGTERM)  # Windows has no SIGKILL
SIGNAL_NAMES = {signal.SIGTERM: "SIGTERM", KILL: "SIGKILL"}

update = Update()


@update.every(TICK, unless="paused")
def refresh(m: Monitor):
    return (m, sample) if m.due else m


@update.on(Sample)
def on_sample(m: Monitor, s: Sample) -> Monitor:
    return with_sample(m, s, time.monotonic())


@update.on(Resize)
def resized(m: Monitor, msg: Resize) -> Monitor:
    return m.set(width=msg.width)


# ---------------------------------------------------------------- filter


def typed(m: Monitor) -> Monitor:
    return filtered(m)


def done_filtering(m: Monitor):
    return m.set(searching=False), focus("procs")


def clear_filter(m: Monitor):
    return filtered(m.set(searching=False, query=Field())), focus("procs")


@update.key("/", help="filter")
def start_search(m: Monitor):
    return m.set(searching=True), focus("query")


# ---------------------------------------------------------------- table


@update.key("s", help="sort", when="flat")
def sort_next(m: Monitor) -> Monitor:
    column = (m.procs.sort[0] + 1) % len(COLUMNS) if m.procs.sort else CPU
    return m.set(procs=m.procs.set(sort=(column, column not in (NAME, len(COLUMNS) - 1))))  # text: ascending


@update.key("t", help="tree")
def toggle_tree(m: Monitor) -> Monitor:
    tree = not m.tree
    procs = m.procs.set(sort=None if tree else BY_CPU)  # the tree keeps its own order
    rows = process_rows(tree, m.last, m.before) if m.last else ()
    return filtered(m.set(tree=tree, procs=procs, rows=rows))


@update.key("x", help="end", when="procs")
def ask_end(m: Monitor):
    return ask_signal(m, signal.SIGTERM)


@update.key("X", help="kill", when="procs")
def ask_kill(m: Monitor):
    return ask_signal(m, KILL)


def ask_signal(m: Monitor, sig: int):
    pid = int(m.procs.current[0])
    proc = m.proc(pid)
    name = proc.name if proc else "?"
    kill = sig != signal.SIGTERM
    question = (f"Kill {name} (pid {pid})? SIGKILL cannot be caught: unsaved work is lost." if kill
                else f"End {name} (pid {pid})? It receives SIGTERM.")
    return m.set(ending=(pid, sig)), confirm(question, title="Kill process" if kill else "End process",
                                             yes="Kill" if kill else "End", danger=True, on_yes=send_signal)


def send_signal(m: Monitor):
    if m.ending is None:
        return m
    pid, sig = m.ending
    name = SIGNAL_NAMES.get(sig, str(sig))
    try:
        os.kill(pid, sig)
    except OSError as e:
        return m.set(ending=None), toast(f"pid {pid}: {e.strerror or e}", "error", f"Could not send {name}")
    return m.set(ending=None), toast(f"{name} sent to pid {pid}", "success")


# ---------------------------------------------------------------- timer


@update.key("p", help="pause")
def pause(m: Monitor) -> Monitor:
    return m.set(paused=not m.paused)


@update.key("+", "-", help="interval")
def change_interval(m: Monitor, key: Key) -> Monitor:
    step = 1 if key.name == "+" else -1
    return m.set(interval=min(len(INTERVALS) - 1, max(0, m.interval + step)))
