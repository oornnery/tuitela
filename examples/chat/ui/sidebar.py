"""The side panel: the conversation, its context, what the agent plans, runs, changed and read, and what it knows
about the project."""

from __future__ import annotations

from tuitela import Box, Clickable, Col, Collapsible, Progress, Row, Text, Viewport

from .bench.update import cmd_edit
from .changes import change_row
from .commands import cmd_rename, toggle_section
from .config import PENCIL
from .notes import open_note
from .plan import progress, step_row
from .state import Chat, Entry, counted
from .tasks import running_summary, task_row
from .tool_text import arguments

SIDEBAR_WIDTH = 36
CONTEXT_WARN = 0.8  # fraction of the window from which the bar changes color
NO_INSTRUCTIONS = "none: AGENTS.md or CLAUDE.md"


def fact(label: str, value: str) -> Text:
    return Text((f"{label} ", "$muted"), value, wrap=False)


def side_section(m: Chat, name: str, summary: str, *lines):
    """Panel section that opens and closes with a click on its title."""
    return Collapsible(Text(name, style="bold"), *lines, open=name not in m.closed, summary=summary,
                       on_toggle=toggle_section, value=name, focusable=False, id=("side", name))


def context_section(m: Chat):
    """How much of the model's window the conversation takes, the tokens spent and the cost."""
    window = m.limits.get(m.model_name, (0, 0.0, 0.0))[0]
    used = f"{m.context:,} tokens"
    lines = [Text(used, style="$muted")]
    if window:
        ratio = m.context / window
        lines = [Text((f"{ratio:.0%} used", "bold"), (f"  {compact(m.context)} / {compact(window)}", "$muted")),
                 Progress(ratio, style="$warning" if ratio > CONTEXT_WARN else "$primary", grow=1)]
    i, o = m.tokens
    lines += [fact("↑ input", f"{i:,}"), fact("↓ output", f"{o:,}"), fact("spent", f"${m.cost:.2f}"),
              fact("messages", str(sum(e.role == "user" for e in m.entries)))]
    return side_section(m, "Context", used, *lines)


def compact(n: int) -> str:
    """330300 -> 330.3K, 1000000 -> 1M."""
    for size, unit in ((1_000_000, "M"), (1_000, "K")):
        if n >= size:
            return f"{n / size:.1f}".removesuffix(".0") + unit
    return str(n)


def file_row(name: str):
    return Clickable(Text(name, style="$secondary", wrap=False), on_click=cmd_edit, value=name, key=("file", name),
                     tip="open in the editor")


def note_row(name: str):
    return Clickable(Text(name, style="$secondary", wrap=False), on_click=open_note, value=name, key=("note", name),
                     tip="read the note, or delete it")


def file_read(e: Entry) -> str:
    """The file a message put in the context: one you mentioned, or one the assistant read."""
    if e.role == "read":
        return e.text
    if e.role == "tool" and e.text == "read_file":
        return (arguments(e.detail.split("\n")[0]) or {}).get("path", "")
    return ""


def sections(m: Chat):
    """Those with nothing to say stay out, except the ones that tell what the agent can use."""
    files = list(dict.fromkeys(filter(None, map(file_read, m.entries))))
    tools: dict[str, int] = {}
    for e in m.entries:
        if e.role == "tool":
            tools[e.text] = tools.get(e.text, 0) + 1
    none = Text("none yet", style="$muted")
    yield context_section(m)
    if m.plan:
        yield side_section(m, "Plan", progress(m), *map(step_row, m.plan))
    if m.tasks:
        yield side_section(m, "Tasks", running_summary(m), *(task_row(t) for t in reversed(m.tasks)))
    if m.edits:
        yield side_section(m, "Changes", str(len(m.edits)), *(change_row(e) for e in reversed(m.edits)))
    yield side_section(m, "Files", str(len(files)), *(map(file_row, files) if files else [none]))
    yield side_section(m, "Tools", counted(sum(tools.values()), "call"),
                       *([fact(f"{n}×", name) for name, n in tools.items()] or [none]))
    yield side_section(m, "Instructions", m.instructions or "none",
                       file_row(m.instructions) if m.instructions else Text(NO_INSTRUCTIONS, style="$muted"))
    yield side_section(m, "Memory", counted(len(m.notes), "note"), *(map(note_row, m.notes) if m.notes else [none]))


def sidebar(m: Chat):
    """Name (click to rename), environment, and sections that collapse with a click. The wheel scrolls them when they
    are taller than the screen."""
    with Box(style="on $surface", padding=(1, 2), width=SIDEBAR_WIDTH, grow=1), Col(gap=1):
        with Col():
            yield Clickable(Row(Text(m.name, style="bold", wrap=False, grow=1), Text(f" {PENCIL}", style="$muted")),
                            on_click=cmd_rename, key="title", tip="click to rename the conversation (/rename)")
            yield fact("folder", m.root.name)
            if m.branch:
                yield fact("branch", m.branch)
            yield fact("session", m.session or "—")
        yield Viewport(Col(*sections(m), gap=1), grow=1)
        yield Text(str(m.root), style="$muted", wrap=False)
