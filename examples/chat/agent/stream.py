"""Streaming cmd: agent events and bridge requests become messages for the update."""

from __future__ import annotations

import asyncio
from collections.abc import MutableSet
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_ai import Agent, AgentRunResultEvent, CancellationToken, RunCancelled
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ThinkingPart,
    ThinkingPartDelta,
    UserPromptPart,
)
from pydantic_ai.models.openrouter import OpenRouterModelSettings
from pydantic_ai_harness.planning import PlanItem
from pydantic_ai_harness.sub_agents import DelegationTasks

from .bridge import Bridge, Changed, Traced
from .build import build_agent
from .config import ROOT
from .team import Reports, task_news

STOPPED = "stopped"  # the error of a turn the user ended
PLAN_WRITES = ("write_plan", "add_task", "update_task_status", "update_task_statuses", "remove_task")


@dataclass(frozen=True)
class Delta:
    run: int
    text: str


@dataclass(frozen=True)
class Thought:
    run: int
    text: str


@dataclass(frozen=True)
class ToolCall:
    run: int
    name: str
    args: str
    call: str = ""  # id of the call: tools can run side by side, and each result names its call


@dataclass(frozen=True)
class ToolResult:
    run: int
    content: str
    call: str = ""


@dataclass(frozen=True)
class Planned:
    """The plan of the assistant, after a change."""

    run: int
    steps: tuple[PlanItem, ...]


@dataclass(frozen=True)
class Done:
    run: int
    history: tuple
    tokens: tuple[int, int]
    context: int = 0  # tokens the conversation takes now (the last request to the model and its answer)


@dataclass(frozen=True)
class Failed:
    run: int
    error: str
    history: tuple = ()  # the turn that failed (prompt + what went wrong), so the model knows about it next time


def failed_turn(history: tuple, prompt: str, error: str) -> tuple:
    """The history plus the prompt that failed and a note of the error, as two messages."""
    note = f"[this turn stopped before an answer: {error}]"
    asked, told = ModelRequest(parts=[UserPromptPart(content=prompt)]), ModelResponse(parts=[TextPart(content=note)])
    return (*history, asked, told)


def translate(ev: Any, run: int):
    """Pydantic AI event -> chat message (or None when the screen does not care)."""
    match ev:
        case PartStartEvent(part=TextPart(content=text)) if text:
            return Delta(run, text)
        case PartDeltaEvent(delta=TextPartDelta(content_delta=text)) if text:
            return Delta(run, text)
        case PartStartEvent(part=ThinkingPart(content=text)) if text:
            return Thought(run, text)
        case PartDeltaEvent(delta=ThinkingPartDelta(content_delta=text)) if text:
            return Thought(run, text)
        case FunctionToolCallEvent(part=part):
            return ToolCall(run, part.tool_name, part.args_as_json_str(), part.tool_call_id)
        case FunctionToolResultEvent(part=part):
            return ToolResult(run, str(getattr(part, "content", part)), part.tool_call_id)
        case AgentRunResultEvent(result=result):
            u = result.usage
            last = getattr(result.all_messages()[-1], "usage", None)  # usage of the last model response only
            context = (getattr(last, "input_tokens", 0) or 0) + (getattr(last, "output_tokens", 0) or 0)
            return Done(run, tuple(result.all_messages()), (u.input_tokens, u.output_tokens), context)
    return task_news(ev, run)


@dataclass(frozen=True)
class Request:
    """What a question needs to run."""

    model: Any
    prompt: str
    history: tuple
    run: int
    token: CancellationToken
    effort: str = "off"
    mode: str = "read-only"
    remembered: MutableSet | None = None
    root: Path = ROOT
    number: int = 1  # of the conversation
    inbox: Any = None  # what other conversations wrote to this one, when this answer is to read it
    plan: tuple[PlanItem, ...] = ()  # as the last answer left it
    tasks: DelegationTasks = field(default_factory=DelegationTasks)  # its sub-agents: `tasks.cancel(id)` stops one


async def last_steps(bridge: Bridge, waiting: asyncio.Future) -> list[Traced | Changed]:
    """The steps still in the queue when a turn ends. A request there has nobody left waiting for its answer."""
    await asyncio.sleep(0)  # what was put in the queue reaches `waiting`
    left = [waiting.result()] if waiting.done() else []
    while not bridge.queue.empty():
        left.append(bridge.queue.get_nowait())
    return [step for step in left if isinstance(step, (Traced, Changed))]


async def told(ev: Any, bridge: Bridge, run: int) -> list[Any]:
    """The messages of one event: its translation, and the plan after a call that changed it."""
    msg = translate(ev, run)
    messages = [] if msg is None else [msg]
    if isinstance(ev, FunctionToolResultEvent) and ev.part.tool_name in PLAN_WRITES:
        messages.append(Planned(run, tuple(await bridge.plan.get_items())))
    return messages


async def merged(events: Any, bridge: Bridge, run: int, pending: set[asyncio.Future]):
    """The messages of a turn in the order they come: each `Ask` of the bridge (it goes straight to the update)
    and each event of the agent, translated, until the events end. `pending` holds the two waits in progress,
    for the caller to cancel when the turn ends."""
    next_event = asyncio.ensure_future(events.__anext__())
    next_ask = asyncio.ensure_future(bridge.queue.get())
    while True:
        pending.clear()
        pending.update((next_event, next_ask))
        done, _ = await asyncio.wait({next_event, next_ask}, return_when=asyncio.FIRST_COMPLETED)
        if next_ask in done:
            yield next_ask.result()
            next_ask = asyncio.ensure_future(bridge.queue.get())
            pending.add(next_ask)
        if next_event not in done:
            continue
        ended = next_event.exception()
        for msg in await (last_steps(bridge, next_ask) if ended else told(next_event.result(), bridge, run)):
            yield msg
        if isinstance(ended, StopAsyncIteration):
            return
        if ended is not None:
            raise ended
        next_event = asyncio.ensure_future(events.__anext__())


def ask(req: Request):
    async def stream():
        bridge = Bridge(req.run)
        await bridge.plan.set_items(list(req.plan))
        settings = (OpenRouterModelSettings(openrouter_reasoning={"effort": req.effort})
                    if req.effort != "off" else None)
        pending: set[asyncio.Future] = set()
        mine = str(req.number)
        try:
            agent = build_agent(req.model, bridge, mode=req.mode, root=req.root, number=req.number, inbox=req.inbox,
                                remembered=req.remembered if req.remembered is not None else set())
            async with req.tasks.opened(), agent.run_stream_events(
                    req.prompt, message_history=list(req.history), model_settings=settings,
                    cancellation_token=req.token, conversation_id=mine,
                    capabilities=[Reports(req.tasks, conversation_id=mine, priority="asap")]) as events:
                with req.tasks.bind():
                    async for msg in merged(events.__aiter__(), bridge, req.run, pending):
                        yield msg
        except RunCancelled:
            yield Failed(req.run, STOPPED, failed_turn(req.history, req.prompt, "the user stopped it"))
        except Exception as e:  # noqa: BLE001 - any failure of a turn is shown in the conversation
            error = f"{type(e).__name__}: {e}"
            yield Failed(req.run, error, failed_turn(req.history, req.prompt, error))
        finally:
            for f in pending:
                f.cancel()

    return stream


COMPACT_INSTRUCTIONS = "You write faithful, compact summaries of conversations between a user and a coding assistant."
COMPACT_PROMPT = (
    "Summarize the conversation so far so that it can continue from the summary alone. Keep: what the user "
    "wants, decisions made, files and facts found, results of commands, and what is still open. Use short "
    "bullet points. Reply with the summary only."
)
SUMMARY_HEADER = "Summary of the conversation so far:"
SUMMARY_ACK = "Understood. I will continue from this summary."


@dataclass(frozen=True)
class Compacted:
    """The history was replaced by a summary (two messages: the summary and an acknowledgement)."""

    run: int
    summary: str
    history: tuple
    tokens: tuple[int, int]


def compact(model: Any, history: tuple, run: int):
    """Cmd: ask the model for a summary of `history` and return the short history that replaces it."""

    async def summarize() -> Any:
        try:
            result = await Agent(model, instructions=COMPACT_INSTRUCTIONS).run(COMPACT_PROMPT,
                                                                              message_history=list(history))
        except Exception as e:  # noqa: BLE001 - any failure of a turn is shown in the conversation
            return Failed(run, f"{type(e).__name__}: {e}")
        summary = str(result.output).strip()
        short = (ModelRequest(parts=[UserPromptPart(content=f"{SUMMARY_HEADER}\n{summary}")]),
                 ModelResponse(parts=[TextPart(content=SUMMARY_ACK)]))
        usage = result.usage
        return Compacted(run, summary, short, (usage.input_tokens, usage.output_tokens))

    return summarize
