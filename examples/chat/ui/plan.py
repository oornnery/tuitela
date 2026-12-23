"""The steps the assistant wrote for itself, in the side panel and in /plan."""

from __future__ import annotations

from pydantic_ai_harness.planning import PlanItem

from tuitela import Col, Row, Text, Viewport, fx

from .state import Chat, Entry

ICONS = {"pending": ("○", "$muted"), "in_progress": ("▸", "$secondary"), "completed": ("✓", "$success"),
         "cancelled": ("×", "$muted"), "blocked": ("■", "$warning")}


def progress(m: Chat) -> str:
    return f"{sum(s.status.value == 'completed' for s in m.plan)}/{len(m.plan)}"


def step_row(s: PlanItem):
    icon, color = ICONS[s.status.value]
    now = s.status.value == "in_progress"
    text = (s.active_form if now else "") or s.content
    return Row(Text(f"{icon} ", style=color), Text(text, style="$fg" if now else "$muted", grow=1))


def cmd_plan(m: Chat, _arg: str = ""):
    """/plan: the same steps where the side panel does not fit."""
    if not m.plan:
        return m.add(Entry("info", "the assistant wrote no plan in this conversation"))
    return m, fx.alert(Viewport(Col(*map(step_row, m.plan)), grow=1), title=f"Plan {progress(m)}")
