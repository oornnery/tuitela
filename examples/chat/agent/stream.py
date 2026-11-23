"""Cmd de streaming: eventos do agente e pedidos da ponte viram mensagens para o update."""

from __future__ import annotations

import asyncio
from collections.abc import MutableSet
from dataclasses import dataclass
from typing import Any

from pydantic_ai import AgentRunResultEvent, CancellationToken, RunCancelled
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ThinkingPart,
    ThinkingPartDelta,
)
from pydantic_ai.models.openrouter import OpenRouterModelSettings

from .bridge import Bridge
from .build import build_agent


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


@dataclass(frozen=True)
class ToolResult:
    run: int
    content: str


@dataclass(frozen=True)
class Done:
    run: int
    history: tuple
    tokens: tuple[int, int]
    context: int = 0  # tokens que a conversa ocupa agora (o último pedido ao modelo e a resposta dele)


@dataclass(frozen=True)
class Failed:
    run: int
    error: str


def translate(ev: Any, run: int):
    """Evento do Pydantic AI -> mensagem do chat (ou None se não interessa à tela)."""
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
            return ToolCall(run, part.tool_name, part.args_as_json_str())
        case FunctionToolResultEvent(part=part):
            return ToolResult(run, str(getattr(part, "content", part)))
        case AgentRunResultEvent(result=result):
            u = result.usage
            last = getattr(result.all_messages()[-1], "usage", None)  # uso só da última resposta do modelo
            context = (getattr(last, "input_tokens", 0) or 0) + (getattr(last, "output_tokens", 0) or 0)
            return Done(run, tuple(result.all_messages()), (u.input_tokens, u.output_tokens), context)
    return None


@dataclass(frozen=True)
class Request:
    """O que uma pergunta precisa para rodar."""

    model: Any
    prompt: str
    history: tuple
    run: int
    token: CancellationToken
    effort: str = "off"
    mode: str = "read-only"
    remembered: MutableSet | None = None


def ask(req: Request):
    async def stream():
        bridge = Bridge(req.run)
        agent = build_agent(req.model, bridge, mode=req.mode,
                            remembered=req.remembered if req.remembered is not None else set())
        settings = (OpenRouterModelSettings(openrouter_reasoning={"effort": req.effort})
                    if req.effort != "off" else None)
        pending: set[asyncio.Future] = set()
        try:
            async with agent.run_stream_events(req.prompt, message_history=list(req.history), model_settings=settings,
                                               cancellation_token=req.token) as events:
                it = events.__aiter__()
                next_event = asyncio.ensure_future(it.__anext__())
                next_ask = asyncio.ensure_future(bridge.queue.get())
                pending = {next_event, next_ask}
                while True:
                    done, _ = await asyncio.wait({next_event, next_ask}, return_when=asyncio.FIRST_COMPLETED)
                    if next_ask in done:
                        yield next_ask.result()  # o Ask vai direto para o update
                        next_ask = asyncio.ensure_future(bridge.queue.get())
                    if next_event in done:
                        try:
                            ev = next_event.result()
                        except StopAsyncIteration:
                            break
                        msg = translate(ev, req.run)
                        if msg is not None:
                            yield msg
                        next_event = asyncio.ensure_future(it.__anext__())
                    pending = {next_event, next_ask}
        except RunCancelled:
            yield Failed(req.run, "interrompido")
        except Exception as e:
            yield Failed(req.run, f"{type(e).__name__}: {e}")
        finally:
            for f in pending:
                f.cancel()

    return stream
