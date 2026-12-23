"""The debug pane: every step of the agents of a conversation, each with the full text behind it."""

from __future__ import annotations

import time

from tuitela import Col, List, ListState, Model, Panel, Text, Viewport, fx

from ..agent.bridge import Traced
from .config import DEBUG_KEY
from .state import Chat

STEPS_KEPT = 300  # of each conversation
PANE_ROWS = 9  # height of the pane, with its border
DETAIL_WIDTH = 100
KIND_WIDTH = 8
COLORS = {"request": "$primary", "answer": "$secondary", "tool": "$success", "retry": "$warning", "asked": "$warning",
          "error": "$error"}


class Step(Model):
    at: str  # the time of day
    kind: str
    title: str
    detail: str = ""
    seconds: float = 0.0
    who: str = ""


def traced(m: Chat, msg: Traced) -> Chat:
    """Add a step; the mark follows the end while it is there. An answer also says how full the context is."""
    step = Step(time.strftime("%H:%M:%S", time.localtime()), msg.kind, msg.title, msg.detail, msg.seconds, msg.who)
    old = m.trace
    at_end = old.index >= len(old) - 1
    items = (*old.items, step)[-STEPS_KEPT:]
    trace = ListState(items, len(items) - 1) if at_end else old.with_items(items)
    return m.set(trace=trace, context=msg.context if msg.context and not msg.who else m.context)


def step_line(s: Step) -> Text:
    took = f"  {s.seconds:.1f}s" if s.seconds else ""
    who = (f"{s.who} · ", "$secondary") if s.who else ""
    return Text((f"{s.at}  ", "$muted"), (s.kind.ljust(KIND_WIDTH), COLORS[s.kind]), who, s.title, (took, "$muted"),
                wrap=False)


def open_step(m: Chat, s: Step):
    title = " · ".join(part for part in (s.who, s.kind, s.title) if part)
    return m, fx.alert(Viewport(Col(*map(Text, s.detail.split("\n"))), grow=1), title=title, width=DETAIL_WIDTH)


def cmd_debug(m: Chat, _arg: str = "") -> Chat:
    """/debug (f8): show or hide what the agents do, step by step. The terminal has the same place on the screen."""
    return m.set(debugging=m.term_open or not m.debugging, term_open=False)


def debug_pane(m: Chat):
    with Panel(title="debug", subtitle=f"click a step to open it · {DEBUG_KEY} hides", padding=(0, 1),
               height=PANE_ROWS):
        yield List(m.trace, render=step_line, on_pick=open_step, grow=1,
                   empty="nothing yet: each request to the model, answer and tool shows here")
