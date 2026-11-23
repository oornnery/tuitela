"""Ponte entre o agente e a tela.

O agente roda numa task; quando o harness precisa de uma pessoa (permissão do `Permissions`,
pergunta do `AskUser`, aprovação de outra ferramenta), a ponte põe um `Ask` numa fila e espera
um future. O stream entrega o `Ask` ao update, que abre um diálogo; a resposta resolve o future.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from pydantic_ai import DeferredToolRequests, DeferredToolResults, RunContext
from pydantic_ai_harness.ask_user import AskUserAnswer, AskUserRequest, AskUserResponse
from pydantic_ai_harness.permissions import PermissionDecision, PermissionRequest

YES, ALWAYS, NO = "Sim", "Sim, e não perguntar de novo", "Não"
TITLES = {"command": "Rodar comando?", "write": "Alterar arquivo?"}
# motivos que o harness manda em inglês; os outros (ex.: os das nossas regras) passam como vieram
REASONS = {
    "Read-only mode asks before every command.": "O modo read-only pergunta antes de cada comando.",
    "Read-only mode asks before every file write.": "O modo read-only pergunta antes de cada escrita.",
}


@dataclass(frozen=True)
class Ask:
    """Pedido do agente para a pessoa. `future` recebe a opção escolhida (ou None se cancelar)."""

    run: int
    kind: str  # "permission" ou "question"
    title: str
    subject: str
    reason: str
    options: tuple[str, ...]
    language: str | None = None  # para mostrar o assunto como código ("bash" num comando)
    future: asyncio.Future = field(default=None, compare=False)  # type: ignore[assignment]


class Bridge:
    def __init__(self, run: int) -> None:
        self.run = run
        self.queue: asyncio.Queue[Ask] = asyncio.Queue()

    async def _ask(self, **fields) -> str | None:
        future = asyncio.get_running_loop().create_future()
        await self.queue.put(Ask(self.run, future=future, **fields))
        return await future

    async def approve(self, request: PermissionRequest) -> PermissionDecision:
        """Approver do `ask_permissions` do harness (escritas e comandos)."""
        command = request.action == "command"
        answer = await self._ask(kind="permission", title=TITLES.get(request.action, "Permitir?"),
                                 subject=request.subject, reason=REASONS.get(request.reason, request.reason or ""),
                                 options=(YES, ALWAYS, NO), language="bash" if command else None)
        return PermissionDecision(approved=answer in (YES, ALWAYS), remember=answer == ALWAYS)

    async def approve_other(self, ctx: RunContext, requests: DeferredToolRequests) -> DeferredToolResults:
        """Aprovações que o `ask_permissions` deixa passar (ex.: a regra 'ask' da busca na web)."""
        approvals: dict[str, bool] = {}
        for call in requests.approvals:
            args = ", ".join(f"{k}={v!r}" for k, v in call.args_as_dict().items())
            answer = await self._ask(kind="permission", title="Permitir ferramenta?",
                                     subject=f"{call.tool_name}({args})", reason="", options=(YES, NO))
            approvals[call.tool_call_id] = answer == YES
        return DeferredToolResults(approvals=approvals)

    async def answer(self, request: AskUserRequest) -> AskUserResponse:
        """Answerer do `AskUser`: cada pergunta vira um diálogo de escolha.

        shortcut: perguntas `multi_select` aceitam uma opção só; trocar por uma lista com marcação se precisar.
        """
        answers = []
        for q in request.questions:
            pick = await self._ask(kind="question", title=q.header, subject=q.question, reason="",
                                   options=tuple(o.label for o in q.options))
            if pick is None:
                return AskUserResponse(cancelled=True)
            answers.append(AskUserAnswer(header=q.header, selected=(pick,)))
        return AskUserResponse(answers=tuple(answers))
