"""What runs beside the answer: the sub-agents, and the commands left in the background. How each message changes
them, and how they show."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Sequence
from functools import partial

from tuitela import Clickable, Col, Row, Spinner, Text, Viewport, fx

from ..agent.background import CHECK, START, STOP, CommandSeen, command_tool, is_over, started_id
from ..agent.bridge import Traced
from ..agent.team import TaskAssigned, TaskDetached, TaskEnded, TaskStep
from .chats import switch
from .debug import traced
from .state import BROKEN, DONE, RUNNING, STOPPED, Chat, Entry, Task
from .tool_text import arguments, plain_args, short_result

STEPS_KEPT = 100  # of each sub-agent
TASKS_KEPT = 30  # in the panel, the latest; one still running is never dropped
ICONS = {DONE: ("✓", "$success"), BROKEN: ("×", "$error"), STOPPED: ("■", "$muted")}
STOP_IT, LEAVE_IT = "Stop it", "Close"
LAST_LINES = 8  # of the steps and of the output, in the dialog of a running task
TASK_WIDTH = 80
MINUTE = 60


def add_task(m: Chat, task: Task) -> Chat:
    tasks = (*m.tasks, task)
    old = [t.id for t in tasks if t.state != RUNNING][:max(0, len(tasks) - TASKS_KEPT)]
    return m.set(tasks=tuple(t for t in tasks if t.id not in old))


def change_task(m: Chat, task_id: str, **changes) -> Chat:
    return m.set(tasks=tuple(t.set(**changes) if t.id == task_id else t for t in m.tasks))


def find_task(m: Chat, task_id: str) -> Task | None:
    return next((t for t in m.tasks if t.id == task_id), None)


# ---------------------------------------------------------------- sub-agents


def assigned(m: Chat, msg: TaskAssigned) -> Chat:
    return add_task(m, Task(id=msg.id, name=msg.agent, title=msg.prompt, root=m.root, started=time.monotonic()))


def stepped(m: Chat, msg: TaskStep) -> Chat:
    task = find_task(m, msg.id)
    if task is None:
        return m
    step = " ".join(part for part in (msg.text, plain_args(msg.args) if msg.args else "") if part)
    return change_task(m, msg.id, steps=(*task.steps, step)[-STEPS_KEPT:])


def detached(m: Chat, msg: TaskDetached) -> Chat:
    return change_task(m, msg.id, detached=True)


def ended(m: Chat, msg: TaskEnded) -> Chat:
    """The report of one in the background joins the conversation. The others need no line of their own: their
    report is the result of the call that is already there."""
    task = find_task(m, msg.id)
    if task is None:
        return m
    m = change_task(m, msg.id, state=msg.outcome, output=msg.output, ended=time.monotonic())
    if msg.outcome == "failed":
        m = traced(m, Traced(msg.run, "error", "it failed", msg.output, who=task.name))
    if not task.detached:
        return m
    call = json.dumps({"task": task.title})
    return m.add(Entry("tool", task.name, f"{call}\n{short_result(msg.output or msg.outcome)}", received=msg.output))


def settle_agents(m: Chat) -> Chat:
    """The answer ended: a sub-agent that had not finished was stopped with it."""
    now = time.monotonic()
    return m.set(tasks=tuple(t.set(state=STOPPED, ended=now) if t.state == RUNNING and not t.command else t
                             for t in m.tasks))


# ---------------------------------------------------------------- commands in the background


def follow_command(m: Chat, call: Entry, result: str) -> Chat:
    """What the tools for background commands returned: one started, one looked at, one stopped."""
    args = arguments(call.detail) or {}
    if call.text == START:
        command_id = started_id(result)
        if not command_id:
            return m
        return add_task(m, Task(id=command_id, name="command", title=args.get("command", ""), command=True,
                                detached=True, root=m.root, started=time.monotonic()))
    task = find_task(m, args.get("command_id", "")) if call.text == STOP else None
    if task is None or task.state != RUNNING or not is_over(result):  # a denied stop leaves it running
        return m
    return change_task(m, task.id, state=STOPPED, output=result, ended=time.monotonic())


def look_at_commands(m: Chat):
    """Cmds that look at every command still running, in any conversation."""
    return m, [command_tool(c.root, CHECK, c.id) for t in m.talks for c in t.commands]


def command_seen(m: Chat, msg: CommandSeen):
    """Commands outlive the answer that started them, so the news goes by the command, not by the run."""
    there = next((t for t in m.talks if any(c.id == msg.id for c in t.commands)), None)
    if there is None:
        return m
    task = next(c for c in there.commands if c.id == msg.id)
    if msg.running and task.output == msg.output:
        return m
    changes: dict = {"output": msg.output}
    if not msg.running:
        changes |= {"state": STOPPED if msg.stopped else DONE, "ended": time.monotonic()}
    back = switch(change_task(switch(m, there.number), msg.id, **changes), m.number)
    return back if msg.running or msg.stopped else (back, fx.toast(task.title, "info", "Command ended"))


def stop_task(m: Chat, task_id: str):
    """Stop a sub-agent or a command; the assistant hears of it from the harness."""
    task = find_task(m, task_id)
    if task is None or task.state != RUNNING:
        return m
    if task.command:
        return m, command_tool(task.root, STOP, task.id)  # it leaves the list once it really stopped
    team = m.team

    async def cancel() -> None:
        await asyncio.shield(team.cancel(task_id))

    return (m, cancel) if team is not None else m


# ---------------------------------------------------------------- what shows


def seconds(task: Task) -> str:
    spent = int((task.ended or time.monotonic()) - task.started)
    return f"{spent // MINUTE}m{spent % MINUTE:02d}s" if spent >= MINUTE else f"{spent}s"


def task_row(task: Task):
    """Two lines, three for a sub-agent at work: who and for how long, what for, and what it is doing now."""
    icon = Spinner() if task.state == RUNNING else Text(ICONS[task.state][0], style=ICONS[task.state][1], wrap=False)
    lines = [Row(icon, Text(" "), Text(task.name, style="bold", wrap=False, grow=1),
                 Text(seconds(task), style="$muted", wrap=False)),
             Text(f"  {first_line(task.title)}", style="$muted", wrap=False)]
    if task.state == RUNNING and task.steps:
        lines.append(Text(f"  {first_line(task.steps[-1])}", style="$secondary", wrap=False))
    return Clickable(Col(*lines), on_click=open_task, value=task.id, key=("task", task.id))


def first_line(text: str) -> str:
    return text.strip().split("\n")[0]


def running_summary(m: Chat) -> str:
    n = len(m.running_tasks)
    return f"{n} running" if n else str(len(m.tasks))


def open_task(m: Chat, task_id: str):
    """A dialog with a task as it is now: the work it was given, its steps and its report or output. One still
    running can be stopped here, and shows only the end of each part, so the buttons stay in sight."""
    task = find_task(m, task_id)
    if task is None:
        return m
    last = LAST_LINES if task.state == RUNNING else None
    lines: list = [Text(first_line(task.title) if last else task.title), Text("")]
    lines += [Text(f"· {step}", style="$muted", wrap=last is None) for step in tail(task.steps, last)]
    if task.output:
        lines += [Text("")] * bool(task.steps) + [Text(line) for line in tail(task.output.split("\n"), last)]
    title = f"{task.name} · {task.state} · {seconds(task)}"
    if last is None:
        return m, fx.alert(Viewport(Col(*lines), grow=1), title=title, width=TASK_WIDTH)
    return m, fx.choose("", (LEAVE_IT, STOP_IT), title=title, body=lines, on_pick=partial(picked, task_id=task_id))


def tail(lines: Sequence[str], n: int | None) -> Sequence[str]:
    return lines if n is None else lines[-n:]


def picked(m: Chat, option: str, *, task_id: str):
    return stop_task(m, task_id) if option == STOP_IT else m


def cmd_tasks(m: Chat, _arg: str = ""):
    """/tasks: find a sub-agent or a command of this conversation, the latest first."""
    if not m.tasks:
        return m.add(Entry("info", "no sub-agents or background commands in this conversation"))
    rows = [(first_line(t.title) or t.name, t.id, f"{t.name} · {t.state}") for t in reversed(m.tasks)]
    return m, fx.find(rows, title="Tasks", on_pick=open_task)
