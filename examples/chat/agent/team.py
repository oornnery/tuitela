"""The sub-agents: who the assistant can hand work to, what each may do, and the news of what they are doing.

A sub-agent starts with only the task it is given, works in the same folder and asks for the same permissions. It can
work in the background: the assistant goes on, and gets the report as a message when it ends.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic_ai import Agent, RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.messages import FunctionToolCallEvent
from pydantic_ai_harness import FileSystem, RepoContext, Shell, SubAgent, SubAgents
from pydantic_ai_harness.sub_agents import (
    DelegationReports,
    TaskAssignedEvent,
    TaskBackgroundedEvent,
    TaskCancelledEvent,
    TaskCompletedEvent,
    TaskControl,
    TaskFailedEvent,
    TaskProgressEvent,
    TaskQuestionAskedEvent,
)

MAX_RUNNING = 4  # sub-agents working at once in a conversation
TIMEOUT = 900.0  # seconds a sub-agent may take


@dataclass(frozen=True)
class Member:
    name: str
    about: str  # what the assistant reads to choose
    instructions: str
    writes: bool = False  # it also changes files and runs commands (asking first, as the assistant does)


MEMBERS = (
    Member("explorer", "Finds things in the project: where something is, how it works. Only reads.",
           "Search and read the project to answer the task. Reply with the facts and the files (path:line) that show "
           "them, and nothing you did not see."),
    Member("worker", "Carries out one self-contained change: edits files and runs commands.",
           "Do the task and only the task, then check it. Reply with what you changed, what you ran and its result. If "
           "the user denies something, do not insist: say so.", writes=True),
    Member("reviewer", "Reads code or a change and reports real problems. Only reads.",
           "Review what the task names. Report only problems you can show, the worst first, each with its file and "
           "line and how it fails. Say so when there are none."),
)


def tools(who: Member, guards: Callable[[str], list]) -> list:
    if not who.writes:
        return [FileSystem(read_only=True)]
    return [FileSystem(), Shell(tools=("run_command",)), *guards(who.name)]


def team(guards: Callable[[str], list], trace: Callable[[str], AbstractCapability]) -> SubAgents:
    """`guards(name)`: the capabilities that ask the person before the sub-agent `name` writes or runs something.
    `trace(name)`: the one that records what it does."""
    agents = [SubAgent(Agent(name=who.name, description=who.about, instructions=who.instructions,
                             capabilities=[trace(who.name), RepoContext(), *tools(who, guards)]),
                       timeout_seconds=TIMEOUT) for who in MEMBERS]
    return SubAgents(agents=agents, contain_errors=True,
                     task_control=TaskControl(max_running_tasks=MAX_RUNNING, forward_events=True))


class Reports(DelegationReports):
    """Brings the report of each background sub-agent to the assistant. An answer that would end while some still
    work waits for them, or their work would be lost; the reports become its next request."""

    async def after_output_process(self, ctx: RunContext[Any], *, output_context: Any, output: Any) -> Any:
        if not ctx.partial_output:
            await self.owner.wait_children(None)
            self.owner.queue_reports(conversation_id=self.conversation_id, parent_id=None)
        return output


@dataclass(frozen=True)
class TaskAssigned:
    run: int
    id: str
    agent: str
    prompt: str


@dataclass(frozen=True)
class TaskStep:
    """What a sub-agent is doing now."""

    run: int
    id: str
    text: str
    args: str = ""  # of a tool call, as JSON


@dataclass(frozen=True)
class TaskDetached:
    """The assistant went on without waiting for it."""

    run: int
    id: str


@dataclass(frozen=True)
class TaskEnded:
    run: int
    id: str
    outcome: str  # "done", "failed" or "stopped"
    output: str


def task_news(ev: Any, run: int) -> TaskAssigned | TaskStep | TaskDetached | TaskEnded | None:
    """An event of the harness about a sub-agent -> chat message."""
    match ev:
        case TaskAssignedEvent():
            return TaskAssigned(run, ev.task_id, ev.agent_name, ev.prompt)
        case TaskProgressEvent(event=FunctionToolCallEvent(part=part)):
            return TaskStep(run, ev.task_id, part.tool_name, part.args_as_json_str())
        case TaskQuestionAskedEvent():
            return TaskStep(run, ev.task_id, f"asked the assistant: {ev.question}")
        case TaskBackgroundedEvent():
            return TaskDetached(run, ev.task_id)
        case TaskCompletedEvent():
            return TaskEnded(run, ev.task_id, "done", ev.output)
        case TaskFailedEvent():
            return TaskEnded(run, ev.task_id, "failed", ev.error)
        case TaskCancelledEvent():
            return TaskEnded(run, ev.task_id, "stopped", "")
    return None
