"""The monitor's keys, timer and callbacks."""

from __future__ import annotations

import os
import signal
import time
from functools import partial

from monitor.probe import Sample, sample
from monitor.state import BY_CPU, COLUMNS, CPU, INTERVALS, NAME, TICK, Monitor, filtered, process_rows, with_sample
from tuitela import Field, Update, confirm, focus, focus_back, toast

KILL = getattr(signal, "SIGKILL", signal.SIGTERM)  # Windows has no SIGKILL

update = Update()


@update.every(TICK, unless="paused")
def refresh(m: Monitor):
    return (m, sample) if m.due else m


@update.on(Sample)
def on_sample(m: Monitor, s: Sample) -> Monitor:
    return with_sample(m, s, time.monotonic())


# ---------------------------------------------------------------- filter


def typed(m: Monitor) -> Monitor:
    return filtered(m)


def done_filtering(m: Monitor):
    return m.set(searching=False), focus_back()


def clear_filter(m: Monitor):
    return filtered(m.set(searching=False, query=Field())), focus_back()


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
    return ask_signal(m, kill=False)


@update.key("X", help="kill", when="procs")
def ask_kill(m: Monitor):
    return ask_signal(m, kill=True)


def ask_signal(m: Monitor, *, kill: bool):
    """`kill` comes from the key, not from the signal: on Windows KILL and SIGTERM are the same number."""
    pid = int(m.procs.current[0])
    proc = m.proc(pid)
    name = proc.name if proc else "?"
    question = (f"Kill {name} (pid {pid})? SIGKILL cannot be caught: unsaved work is lost." if kill
                else f"End {name} (pid {pid})? It receives SIGTERM.")
    sig, sig_name = (KILL, "SIGKILL") if kill else (signal.SIGTERM, "SIGTERM")
    return m, confirm(question, title="Kill process" if kill else "End process", yes="Kill" if kill else "End",
                      danger=True, on_yes=partial(send_signal, pid=pid, sig=sig, name=sig_name))


def send_signal(m: Monitor, *, pid: int, sig: int, name: str):
    try:
        os.kill(pid, sig)
    except OSError as e:
        return m, toast(f"pid {pid}: {e.strerror or e}", "error", f"Could not send {name}")
    return m, toast(f"{name} sent to pid {pid}", "success")


# ---------------------------------------------------------------- timer


@update.key("p", help="pause")
def pause(m: Monitor) -> Monitor:
    return m.set(paused=not m.paused)


@update.key("+", help="interval")
def slower(m: Monitor) -> Monitor:
    return m.set(interval=min(len(INTERVALS) - 1, m.interval + 1))


@update.key("-", help="interval")
def faster(m: Monitor) -> Monitor:
    return m.set(interval=max(0, m.interval - 1))
