"""O agente: modelo no OpenRouter + capacidades do Pydantic AI Harness.

- LocalWorkspace + FileSystem: ler, buscar e editar arquivos só dentro da pasta atual
- Shell: rodar comandos (rm e afins bloqueados pelo próprio Shell)
- Permissions: pergunta antes de escritas/comandos conforme o modo; "não perguntar de novo" vale na conversa
- AskUser: o modelo pode fazer perguntas de múltipla escolha
- CurrentTime e busca na web (DuckDuckGo), que pede permissão por uma regra 'ask'
"""

from __future__ import annotations

from collections.abc import MutableSet
from pathlib import Path
from typing import Any

from pydantic_ai import Agent
from pydantic_ai.capabilities import HandleDeferredToolCalls, LocalWorkspace
from pydantic_ai.common_tools.duckduckgo import duckduckgo_search_tool
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai_harness import AskUser, CurrentTime, FileSystem, Permissions, Shell
from pydantic_ai_harness.permissions import PermissionRule, ask_permissions

from .bridge import Bridge
from .config import INSTRUCTIONS, ROOT, SEARCH_RESULTS

SEARCH_TOOL = "duckduckgo_search"


def resolve_model(model: Any, api_key: str | None) -> Any:
    """Nome do OpenRouter vira OpenRouterModel; um Model pronto (ex.: TestModel nos testes) passa direto."""
    if not isinstance(model, str):
        return model
    return OpenRouterModel(model, provider=OpenRouterProvider(api_key=api_key, app_title="tela chat"))


def build_agent(model: Any, bridge: Bridge, *, mode: str, remembered: MutableSet,
                root: Path | None = None) -> Agent:
    """Um agente por pergunta: a ponte (fila de pedidos para a tela) é dessa execução."""
    root = root or ROOT  # lido na chamada, para os testes poderem trocar a pasta
    permissions = Permissions(
        mode,
        remembered=remembered,
        rules=[PermissionRule("ask", tools=[SEARCH_TOOL], reason="busca na web")],
    )
    return Agent(
        model,
        instructions=INSTRUCTIONS,
        tools=[duckduckgo_search_tool(max_results=SEARCH_RESULTS)],
        capabilities=[
            LocalWorkspace(root),
            FileSystem(),
            Shell(),
            CurrentTime(),
            AskUser(answerer=bridge.answer),
            permissions,
            HandleDeferredToolCalls(handler=lambda ctx, requests: ask_permissions(requests, bridge.approve),
                                    id="permissions"),
            HandleDeferredToolCalls(handler=bridge.approve_other, id="other_approvals"),
        ],
    )
