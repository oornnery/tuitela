"""A record of what the agents do: for the debug pane, each request to the model, its answer, each tool and how long
each one took; for the list of changes, what each write changed. It goes on the assistant and on every sub-agent."""

from __future__ import annotations

import asyncio
import difflib
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import ApprovalRequired, CallDeferred, ModelRetry
from pydantic_ai.messages import ModelResponse

from .bridge import Bridge, Changed, Traced

DETAIL_CHARS = 8_000  # kept of each step: a conversation keeps hundreds of them
FILE_WRITES = ("write_file", "edit_file")
COMPARED_BYTES = 1_000_000  # a larger file is not compared
TOO_LARGE = "too large to show what changed"


def cut(text: str) -> str:
    left = len(text) - DETAIL_CHARS
    return f"{text[:DETAIL_CHARS]}\n… {left:,} more characters" if left > 0 else text


def part_text(part: Any) -> str:
    """One part of a message: its kind, the tool it names, and what it holds."""
    name = getattr(part, "tool_name", "")
    held = part.args_as_json_str() if hasattr(part, "args_as_json_str") else getattr(part, "content", "")
    return f"[{part.part_kind}{f' {name}' if name else ''}]\n{held}"


def sent_text(ctx: RunContext[Any], request: Any) -> str:
    """What this request adds. The first of a turn also shows the instructions and the names of the tools."""
    lines = []
    if ctx.run_step <= 1:
        params = request.model_request_parameters
        lines.append("[tools]\n" + ", ".join(t.name for t in params.function_tools))
        lines += [f"[instructions]\n{part.content}" for part in params.instruction_parts or ()]
    lines += [part_text(part) for part in request.messages[-1].parts]
    return cut("\n\n".join(lines))


def content_of(path: Path) -> str | None:
    """The text of a file, empty when there is none yet; None for one too large to compare."""
    try:
        if path.stat().st_size > COMPARED_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def hunks(old: str | None, new: str | None) -> str:
    """What changed, without the lines that name the file: every line left starts with its sign."""
    if old is None or new is None:
        return TOO_LARGE
    before, after = (text.removesuffix("\n").split("\n") if text else [] for text in (old, new))
    lines = difflib.unified_diff(before, after, lineterm="")
    return "\n".join(list(lines)[2:])


@dataclass
class Trace(AbstractCapability[Any]):
    bridge: Bridge
    root: Path
    who: str = ""  # the sub-agent; empty for the assistant

    def note(self, kind: str, title: str, detail: str = "", *, since: float | None = None, context: int = 0) -> None:
        seconds = 0.0 if since is None else time.monotonic() - since
        self.bridge.note(Traced(self.bridge.run, kind, title, detail, seconds, self.who, context))

    async def wrap_model_request(self, ctx: RunContext[Any], *, request_context: Any, handler: Any) -> ModelResponse:
        tools = len(request_context.model_request_parameters.function_tools)
        self.note("request", f"messages {len(request_context.messages)} · tools {tools}",
                  sent_text(ctx, request_context))
        since = time.monotonic()
        response = await handler(request_context)  # an error reaches the pane by `Failed` or `TaskEnded`
        usage = response.usage
        used, wrote = usage.input_tokens or 0, usage.output_tokens or 0
        self.note("answer", f"{used:,} tokens in, {wrote:,} out", cut("\n\n".join(map(part_text, response.parts))),
                  since=since, context=used + wrote)
        return response

    async def wrap_tool_execute(self, ctx: RunContext[Any], *, call: Any, tool_def: Any, args: Any,
                                handler: Any) -> Any:
        since = time.monotonic()
        given = call.args_as_json_str()
        try:
            result = await (self.write(args, handler) if call.tool_name in FILE_WRITES else handler(args))
        except (ApprovalRequired, CallDeferred):  # it did not run: it waits for you, and comes here again
            raise
        except ModelRetry as e:
            self.note("retry", call.tool_name, cut(f"{given}\n\n{e}"), since=since)
            raise
        except Exception as e:
            self.note("error", call.tool_name, cut(f"{given}\n\n{type(e).__name__}: {e}"), since=since)
            raise
        self.note("tool", call.tool_name, cut(f"{given}\n\n{getattr(result, 'return_value', result)}"), since=since)
        return result

    async def write(self, args: Any, handler: Any) -> Any:
        """Run a call that writes a file, and tell what it changed. The harness has its own diff, cut at 8 KB."""
        root = self.root.resolve()
        try:
            path = (root / str(args.get("path", ""))).resolve()
            name = path.relative_to(root).as_posix()
        except ValueError:  # outside the project, or not a path at all: the tool refuses it
            return await handler(args)
        before, existed = await asyncio.to_thread(content_of, path), path.exists()
        result = await handler(args)
        after = await asyncio.to_thread(content_of, path)
        if before != after or after is None or path.exists() != existed:
            diff = await asyncio.to_thread(hunks, before, after)
            self.bridge.note(Changed(self.bridge.run, name, diff))
        return result
