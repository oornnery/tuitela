"""What the agent asks the person (a permission, a question): the dialog, and the answer that lets it go on."""

from __future__ import annotations

from functools import partial

from tuitela import Box, Code, Text, fx

from ..agent.bridge import Ask
from .question import question
from .state import Chat


def request_dialog(aid: int, msg: Ask):
    """The dialog of request `aid`: the agent waits on its future until `answer` is called."""
    subject = Code(msg.subject, msg.language, line_numbers=False) if msg.language else Text(msg.subject)
    body = [Text(""), Box(subject, style="on $bg", padding=(0, 1))]
    if msg.reason:
        body.append(Text(msg.reason, style="$muted"))
    reply = partial(answer, aid=aid)
    if msg.kind == "question":
        return question(msg.subject, msg.options, title=msg.title, about=msg.about, many=msg.many, on_close=reply)
    who = msg.who or "The assistant"  # a sub-agent asks by its name
    return fx.choose(f"{who} wants to:", msg.options, title=msg.title, on_pick=reply, on_cancel=reply, body=body)


def answer(m: Chat, value: str | tuple[str, ...] | None = None, *, aid: int) -> Chat:
    """The answer to request `aid` (None: the dialog was closed without one)."""
    settle(dict(m.asks).get(aid), value)
    return m.set(asks=tuple(a for a in m.asks if a[0] != aid))


def settle(request: Ask | None, value: str | tuple[str, ...] | None = None) -> None:
    """Side effect on purpose: unblocks the agent that waits for this request (None: a no)."""
    if request is not None and not request.future.done():
        request.future.set_result(value)
