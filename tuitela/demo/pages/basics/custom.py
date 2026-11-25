"""Custom widgets: a Node draws itself (`_measure` and `_render`); a Widget also takes keys and clicks and answers
with events, which the App hands to `on_<event>`. Here a Level bar (a Node) and a star Rating (a Widget over a plain
int)."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from .... import Click, Col, Model, Node, Panel, Row, Style, Text, Widget, clamp
from ....render.buffer import Buffer
from ....render.geometry import Rect
from ....render.node import UNSET
from ....render.style import StyleLike
from ...page import Page

STARS = 5
STAR_WIDTH = 2  # a star and the space after it
STEPS = {"left": -1, "h": -1, "right": 1, "l": 1}
LABEL_WIDTH = 9


class Level(Node):
    """A bar filled up to `share` (0 to 1) of its width: it only draws."""

    __slots__ = ("share",)

    def __init__(self, share: float, style: StyleLike = "$success", **layout) -> None:
        super().__init__(style, **layout)
        self.share = share

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        filled = round(rect.w * self.share)
        buf.put(rect.x, rect.y, "█" * filled, self.style.cell, rect)
        buf.put(rect.x + filled, rect.y, "░" * (rect.w - filled), Style(fg="$border").cell, rect)


class Rating(Widget):
    """Stars over a plain int: ←/→ or a click on a star calls `on_change(model, stars)`."""

    __slots__ = ("stars",)
    own_targets = True  # one click target per star: (tag, index)

    def __init__(self, stars: int, *, on_change: Callable | None = None, value: Any = UNSET,
                 key: Hashable | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(style, key=key, value=value, on={"change": on_change}, **layout)
        self.stars = stars

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._clicked_row(msg.target) is not None
        return getattr(msg, "name", None) in STEPS

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        """No state of its own (None): the new value goes out as a "change" event."""
        new = msg.target[1] + 1 if isinstance(msg, Click) else clamp(self.stars + STEPS[msg.name], 0, STARS)
        return None, ((("change", new),) if new != self.stars else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        return STARS * STAR_WIDTH - 1, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        tag = self._tag()
        for i in range(STARS):
            lit = Style(fg="$warning", bold=self.focused) if i < self.stars else Style(fg="$muted")
            x = rect.x + i * STAR_WIDTH
            buf.put(x, rect.y, "★" if i < self.stars else "☆", (self.style | lit).cell, rect)
            buf.regions.append(((tag, i), Rect(x, rect.y, STAR_WIDTH, 1)))


class State(Model):
    taste: int = 3
    service: int = 4


def set_taste(s: State, stars: int) -> State:
    return s.set(taste=stars)


def set_service(s: State, stars: int) -> State:
    return s.set(service=stars)


def label(text: str) -> Text:
    return Text(text, style="$muted", width=LABEL_WIDTH)


def view(s: State):
    mean = (s.taste + s.service) / (2 * STARS)
    with Col(gap=1):
        with Panel(title="Rating(Widget)", subtitle="←/→ or a click on a star"):
            yield Row(label("taste"), Rating(s.taste, on_change=set_taste, key="taste", id="taste"))
            yield Row(label("service"), Rating(s.service, on_change=set_service, key="service", id="service"))
        with Panel(title="Level(Node)", subtitle=f"{mean:.0%}"):
            yield Row(label("overall"), Level(mean, grow=1))
        yield Text("A Node only draws. A Widget is wired by the App: focus, keys, clicks and its callbacks.",
                   style="$muted")


PAGE = Page("Custom widgets", "Basics", "your own Node (drawing) and Widget (keys, clicks, events)", view, '''
class Level(Node):                               # only draws
    def _measure(self, max_w): return max_w, 1
    def _render(self, buf, rect):
        filled = "█" * round(rect.w * self.share)
        buf.put(rect.x, rect.y, filled, self.style.cell, rect)

class Rating(Widget):                            # takes keys (and clicks) too
    def __init__(self, stars, *, on_change=None, key=None, **layout):
        super().__init__(key=key, on={"change": on_change}, **layout)
        self.stars = stars
    def handles(self, msg): return getattr(msg, "name", None) in ("left", "right")
    def react(self, msg):                        # no state of its own: an event
        return None, (("change", self.stars + (1 if msg.name == "right" else -1)),)

Rating(m.taste, on_change=set_taste)             # set_taste(m, stars)
''', State())
