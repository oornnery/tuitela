"""Starting a turn of the agent, whoever asked for it: you, or a message of another conversation."""

from __future__ import annotations

import time

from pydantic_ai import CancellationToken

from ..agent.build import resolve_model
from ..agent.stream import Request, ask
from .chats import new_run
from .state import Chat


def begin(m: Chat, prompt: str, *, guest: bool = False):
    """(model, cmd) of the conversation on the screen answering `prompt`. With `guest`, what started it did not come
    from you, so it asks before every write and command, whatever you allowed in this conversation. Only these turns
    read the messages: one that came in the middle of your own turn would act with the permissions you gave it."""
    mode, remembered = ("read-only", set()) if guest else (m.mode, m.remembered)
    m = new_run(m)
    req = Request(resolve_model(m.model, m.api_key), prompt, m.history, m.run, CancellationToken(), m.effort, mode,
                  remembered, m.root, m.number, m.inbox if guest else None, m.plan)
    m = m.set(busy=True, started=time.monotonic(), token=req.token, team=req.tasks, failed=False,
              edits=tuple(e.set(seen=True) for e in m.edits))  # going on means they were seen
    return m, ask(req)
