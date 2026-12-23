"""The agent: an OpenRouter model + Pydantic AI Harness capabilities.

- LocalWorkspace + FileSystem: read, search and edit files only inside the current folder
- Shell: run commands (rm and the like are blocked by the Shell itself)
- Permissions: asks before writes/commands according to the mode; "don't ask again" lasts for the conversation
- AskUser: the model can ask multiple-choice questions
- CurrentTime and web search (DuckDuckGo), which asks for permission through an 'ask' rule
- SubAgents: hands work to the team in team.py, also in the background, with the same permissions
- RepoContext: follows the project's AGENTS.md or CLAUDE.md; Memory: notes kept between conversations (project.py)
- Planning: a list of steps, shown in the side panel
- Trace: what the agents do, for the debug pane (trace.py)
- Peers: finds the other open conversations and writes to them (mail.py)
"""

from __future__ import annotations

from collections.abc import MutableSet
from functools import partial
from pathlib import Path
from typing import Any

from pydantic_ai import Agent, Tool
from pydantic_ai.capabilities import HandleDeferredToolCalls, LocalWorkspace
from pydantic_ai.common_tools.duckduckgo import duckduckgo_search_tool
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai_harness import AskUser, CurrentTime, FileSystem, Permissions, Planning, RepoContext, Shell
from pydantic_ai_harness.peers import Peers
from pydantic_ai_harness.permissions import PermissionRule, ask_permissions

from .bridge import Bridge
from .config import INSTRUCTIONS, SEARCH_RESULTS
from .mail import Office
from .project import MEMORY_WRITES, memory
from .team import team
from .trace import Trace

SEARCH_TOOL = "duckduckgo_search"


def resolve_model(model: Any, api_key: str | None) -> Any:
    """An OpenRouter name becomes an OpenRouterModel; a ready Model (e.g. TestModel in tests) passes through."""
    if not isinstance(model, str):
        return model
    return OpenRouterModel(model, provider=OpenRouterProvider(api_key=api_key, app_title="tuitela chat"))


def search_tool() -> Tool:
    """Web search that never brings the run down: a failed search (no results, rate limit, network)
    goes back to the model as text, so it can try other words or answer without it."""
    inner = duckduckgo_search_tool(max_results=SEARCH_RESULTS)

    async def duckduckgo_search(query: str) -> Any:
        try:
            return await inner.function(query)
        except Exception as e:  # noqa: BLE001 - any failure building the agent is shown to the user
            return f"search failed ({type(e).__name__}: {e}). Try different words, or answer without searching."

    return Tool(duckduckgo_search, name=SEARCH_TOOL, description=inner.description)


def guards(who: str = "", *, bridge: Bridge, mode: str, remembered: MutableSet) -> list:
    """What asks the person before a write or a command. `who`: the sub-agent that asks (empty: the assistant)."""

    def deferred(ctx, requests):
        """Tool calls that need approval: the user answers in a dialog."""
        return ask_permissions(requests, partial(bridge.approve, who=who))

    rules = [PermissionRule("ask", tools=[SEARCH_TOOL], reason="web search")]
    if mode == "read-only":  # a note is read by every later conversation of the project
        rules.append(PermissionRule("ask", tools=MEMORY_WRITES, reason="notes for later conversations"))
    return [Permissions(mode, remembered=remembered, rules=rules),
            HandleDeferredToolCalls(handler=deferred, id="permissions")]


def build_agent(model: Any, bridge: Bridge, *, mode: str, remembered: MutableSet, root: Path, number: int = 1,
                inbox: Any = None) -> Agent:
    """One agent per question: the bridge (queue of requests to the screen) belongs to that run. `number` and
    `inbox` are those of the conversation, for the other agents to write to it."""
    ask_first = partial(guards, bridge=bridge, mode=mode, remembered=remembered)
    return Agent(
        model,
        instructions=INSTRUCTIONS,
        tools=[search_tool()],
        capabilities=[
            LocalWorkspace(root),
            FileSystem(),
            Shell(),
            CurrentTime(),
            AskUser(answerer=bridge.answer),
            *ask_first(),
            HandleDeferredToolCalls(handler=bridge.approve_other, id="other_approvals"),
            team(ask_first, partial(Trace, bridge, root)),
            RepoContext(),
            memory(root),
            Planning(store=bridge.plan),
            Trace(bridge, root),
            Peers(Office(bridge, number, root), inbox=inbox),
        ],
    )
