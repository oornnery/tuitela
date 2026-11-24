"""The demo page contract: its own state, its own Update, a view and the sample code."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .. import Code, Model, Node, Panel, Update

GROUPS = ("Basics", "Input", "Data", "Visual", "App")


@dataclass(frozen=True)
class Searched:
    """The search text (/) changed: a searchable page resizes its selection to the rows that still match."""

    query: str

    def matches(self, *texts: str) -> bool:
        q = self.query.strip().lower()
        return not q or any(q in t.lower() for t in texts)


@dataclass(frozen=True)
class Ctx:
    """What the shell passes to the page view."""

    query: str = ""  # search text (/), for `searchable` pages
    events: tuple[str, ...] = ()  # latest keys and clicks (for the Events page)

    def matches(self, *texts: str) -> bool:
        q = self.query.strip().lower()
        return not q or any(q in t.lower() for t in texts)


@dataclass(frozen=True)
class Page:
    name: str
    group: str
    about: str
    view: Callable[[Any, Ctx], Node]
    code: str
    state: Any = None  # the page's initial model (None if it keeps nothing)
    update: Update = field(default_factory=Update)  # handlers receive (page state, message)
    searchable: bool = False
    typing: str | Callable[[Any], bool] | None = None  # a field/property name: in a text field (q and t become text)


class Blank(Model):
    """The state of a page that keeps nothing (every page has a state, so the App can find their widgets)."""


def code_box(code: str) -> Panel:
    return Panel(Code(code.strip("\n"), "python", line_numbers=False), title="code", style="on $surface",
                 border_style="$border", title_style="$muted")
