"""The commands the assistant left running (a server, a watcher). They outlive the answer that started them, so the
screen looks at them and stops them with the same harness tools the assistant has."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.capabilities import LocalWorkspace
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai_harness import Shell

START, CHECK, STOP = "start_command", "check_command", "stop_command"
STARTED = re.compile(r"^ID: ([0-9a-f]{32})$", re.MULTILINE)  # in the result of start_command
STATUS = re.compile(r"^\[(status: running|status: finished|stopped)\]$", re.MULTILINE)
UNKNOWN = "[Error: unknown command ID"


@dataclass(frozen=True)
class CommandSeen:
    """What a background command has printed (the end of it), and whether it still runs."""

    id: str
    output: str
    running: bool
    stopped: bool = False  # it ended because it was asked to


def started_id(result: str) -> str:
    """The id in what start_command returned; empty when the command did not start."""
    found = STARTED.findall(result)
    return found[-1] if found else ""


def is_over(result: str) -> bool:
    """Whether a command ended, by what check_command or stop_command returned. The harness writes its status after
    the output, so the last one counts: a command can print the same words."""
    found = STATUS.findall(result)
    return result.startswith(UNKNOWN) or (bool(found) and found[-1] != "status: running")


async def _call(root: Path, tool: str, command_id: str) -> str:
    """Call one tool of the harness Shell without a model: a scripted one asks for it and ends."""

    def script(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        results = [p.model_response_str() for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
        part = TextPart(results[-1]) if results else ToolCallPart(tool, {"command_id": command_id})
        return ModelResponse(parts=[part])

    agent = Agent(FunctionModel(script), capabilities=[LocalWorkspace(root), Shell(tools=(tool,))])
    return (await agent.run("go")).output


def command_tool(root: Path, tool: str, command_id: str):
    """Cmd: look at a command (CHECK) or stop it (STOP)."""

    async def run() -> CommandSeen:
        try:
            text = await _call(root, tool, command_id)
        except Exception as e:  # noqa: BLE001 - shown as its output; it may still run, so it stays in the list
            return CommandSeen(command_id, f"{type(e).__name__}: {e}", True)
        return CommandSeen(command_id, text, not is_over(text), tool == STOP)

    return run


def stop_commands(commands: Iterable[tuple[Path, str]]) -> None:
    """Stop every (folder, id) and wait: for when the app quits, or they would go on without a screen."""

    async def stop_all() -> None:
        await asyncio.gather(*(command_tool(root, STOP, command_id)() for root, command_id in commands))

    asyncio.run(stop_all())
