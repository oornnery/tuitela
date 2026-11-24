"""Collapsible: sections that open and close, kept by the App, in the model, or as a bool with a callback."""

from __future__ import annotations

from .... import BarChart, Collapsible, CollapsibleState, Model, Text, Viewport, col
from ...page import Ctx, Page

SALES = (("jan", 40), ("feb", 65), ("mar", 52), ("apr", 88))


class State(Model):
    details: CollapsibleState = CollapsibleState(open=True)  # in the model: the app reads it
    advanced: bool = False  # a plain bool: on_toggle sets it
    toggles: int = 0


def set_advanced(s: State, is_open: bool) -> State:
    return s.set(advanced=is_open, toggles=s.toggles + 1)


def view(s: State, ctx: Ctx):
    return Viewport(col(
        Collapsible("Summary (kept by the App)",
                    Text("Collapsible(title, body): enter, space or a click on the header opens and closes it."),
                    summary="1 line"),
        Collapsible("Sales (CollapsibleState in the model)", BarChart(SALES, maximum=100), open=s.details,
                    summary=f"{len(SALES)} months"),
        Collapsible("Advanced (a bool and on_toggle)",
                    Text("retries: 3 · timeout: 30s · verbose: off", style="$muted"),
                    open=s.advanced, on_toggle=set_advanced, summary="3 options"),
        Text(f"details open: {s.details.open} · advanced open: {s.advanced} · toggles: {s.toggles}",
             style="$muted"),
        gap=1,
    ), grow=1)


PAGE = Page("Collapsible", "Data", "sections that open and close, with a summary while closed", view, '''
Collapsible("Details", body, summary="1 line")    # the App keeps whether it is open
Collapsible("Sales", chart, open=m.details)           # CollapsibleState in the model
Collapsible("Advanced", body, open=m.advanced, on_toggle=set_open)   # (m, is_open)
''', State())
