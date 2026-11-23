"""Estado do chat."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tela import Model

from ..agent.config import MODEL, MODELS


@dataclass(frozen=True)
class Tick:
    pass


class Entry(Model):
    role: str  # user, assistant, thinking, tool, read, info, error
    text: str
    detail: str = ""
    open: bool = False  # pensamento aberto (clique no cabeçalho ou ctrl+o)


class Chat(Model):
    model: Any = MODEL  # nome no OpenRouter, ou um Model pronto (ex.: TestModel nos testes)
    api_key: str | None = field(default=None, repr=False)
    models: tuple[tuple[str, str], ...] = MODELS  # trocada pela lista da API quando ela chega
    effort: str = "low"  # pensamento: off, low, medium, high
    mode: str = "read-only"  # Permissions do harness: read-only, auto ou full
    # o que foi liberado com "não perguntar de novo"; o harness guarda e consulta este conjunto
    remembered: Any = field(default_factory=set, compare=False, repr=False)
    asks: tuple = ()  # pedidos abertos do agente: ((id, Ask), ...)
    ask_seq: int = 0
    # conversa
    entries: tuple[Entry, ...] = ()
    history: tuple = ()
    session: str = ""
    tokens: tuple[int, int] = (0, 0)
    # campo de texto, menu e histórico de prompts
    draft: str = ""
    cursor: int = 0
    menu: int = 0  # item marcado no popup; -1 fecha o popup de arquivos
    prompts: tuple[str, ...] = ()
    hist_pos: int = -1
    # execução
    busy: bool = False
    run: int = 0
    token: Any = None
    frame: int = 0
    started: int = 0
    scroll: int = 0

    @property
    def model_name(self) -> str:
        return self.model if isinstance(self.model, str) else type(self.model).__name__

    @property
    def ready(self) -> bool:
        """Dá para conversar? Um nome do OpenRouter precisa de chave; um Model pronto, não."""
        return bool(self.api_key) or not isinstance(self.model, str)

    def add(self, entry: Entry) -> Chat:
        return self.set(entries=self.entries + (entry,))

    def replace_last(self, entry: Entry) -> Chat:
        return self.set(entries=self.entries[:-1] + (entry,))
