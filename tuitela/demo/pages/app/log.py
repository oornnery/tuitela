"""Live log: an every() subscription that only runs while the page is open, and a Viewport stuck to the end."""

from __future__ import annotations

from dataclasses import dataclass

from .... import Model, Panel, Scroll, Text, Update, Viewport, clamp, col, every
from ...page import Ctx, Page

EVERY = 0.4
WHEEL_LINES = 3
MAX_LINES = 500
LEVELS = (("INFO", "$primary"), ("INFO", "$primary"), ("DEBUG", "$muted"), ("WARN", "$warning"), ("ERROR", "$error"))
COLORS = dict(LEVELS)
EVENTS = ("request received", "cache updated", "user signed in", "task finished", "slow connection",
          "new version available", "file saved", "login attempt failed")


@dataclass(frozen=True)
class NewLine:
    pass


class State(Model):
    lines: tuple[tuple[str, str, str], ...] = ()  # (time, level, text)
    count: int = 0
    paused: bool = False
    scroll: int = 0


def make_line(n: int) -> tuple[str, str, str]:
    level, _ = LEVELS[(n * 7) % len(LEVELS)]
    return f"{n // 3600:02d}:{n // 60 % 60:02d}:{n % 60:02d}", level, EVENTS[(n * 5) % len(EVENTS)]


def view(s: State, ctx: Ctx):
    lines = [Text((f"{t} ", "$muted"), (f"{lvl:<6}", f"bold {COLORS[lvl]}"), msg, wrap=False)
             for t, lvl, msg in s.lines]
    body = col(*lines) if lines else Text("waiting for lines…", style="$muted")
    return Panel(Viewport(body, s.scroll, anchor="bottom"),
                 title=f"{len(s.lines)} lines · {'paused' if s.paused else 'live'}", focused=ctx.focused, grow=1)


update = Update()


@update.on(NewLine)
def new_line(s: State) -> State:
    return s.set(lines=(s.lines + (make_line(s.count),))[-MAX_LINES:], count=s.count + 1)


@update.key(" ", help="pause/resume")
def pause(s: State) -> State:
    return s.set(paused=not s.paused)


@update.key("c", help="clear")
def clear(s: State) -> State:
    return s.set(lines=(), scroll=0)


def scrolled(s: State, back: int) -> State:
    """`back` lines further from the end (negative: toward it); never past the first line."""
    return s.set(scroll=clamp(s.scroll + back, 0, max(0, len(s.lines) - 1)))


@update.key("up", "k", help="scroll")
def up(s: State) -> State:
    return scrolled(s, 1)


@update.key("down", "j")
def down(s: State) -> State:
    return scrolled(s, -1)


@update.on(Scroll)
def wheel(s: State, msg: Scroll) -> State:
    return scrolled(s, -msg.delta * WHEEL_LINES)


PAGE = Page("Live log", "App", "every() subscription + Viewport stuck to the end", view, '''
App(..., subscriptions=lambda m: [every(0.4, NewLine())] if m.live else [])
Viewport(col(*lines), m.scroll, anchor="bottom")      # 0 = shows the end
''', State(), update, subscriptions=lambda s: [] if s.paused else [every(EVERY, NewLine())])
