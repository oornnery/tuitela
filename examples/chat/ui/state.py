"""Estado do chat."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tela import Field, Model

from ..agent.config import MODEL, MODELS


@dataclass(frozen=True)
class Tick:
    pass


class Entry(Model):
    role: str  # user, assistant, thinking, tool, read, info, error
    text: str
    detail: str = ""
    open: bool = False  # pensamento aberto (clique no cabeçalho ou ctrl+o)


class Prefs(Model):
    """O que a tela mostra; muda em /settings (f2) e fica salvo entre uma conversa e outra."""

    markdown: bool = True  # formata as respostas (desligado: texto puro)
    thinking: bool = True  # mostra o pensamento do modelo
    tools: bool = True  # mostra as chamadas de ferramenta e os arquivos lidos
    header: bool = True  # cabeçalho no topo: pasta, modo, pensamento, modelo e tokens
    sidebar: bool = True  # painel lateral: sessão, arquivos e ferramentas
    compact: bool = False  # passos do agente sem linha em branco entre si


class Chat(Model):
    model: Any = MODEL  # nome no OpenRouter, ou um Model pronto (ex.: TestModel nos testes)
    api_key: str | None = field(default=None, repr=False)
    models: tuple[tuple[str, str], ...] = MODELS  # trocada pela lista da API quando ela chega
    effort: str = "low"  # pensamento: off, low, medium, high
    mode: str = "read-only"  # Permissions do harness: read-only, auto ou full
    prefs: Prefs = Prefs()
    # o que foi liberado com "não perguntar de novo"; o harness guarda e consulta este conjunto
    remembered: Any = field(default_factory=set, compare=False, repr=False)
    asks: tuple = ()  # pedidos abertos do agente: ((id, Ask), ...)
    ask_seq: int = 0
    # conversa
    entries: tuple[Entry, ...] = ()
    history: tuple = ()
    session: str = ""
    title: str = ""  # nome dado à conversa (/rename); vazio mostra a primeira pergunta
    tokens: tuple[int, int] = (0, 0)
    context: int = 0  # tokens que a conversa ocupa na janela do modelo
    cost: float = 0.0  # dólares gastos nesta conversa
    limits: Any = field(default_factory=dict)  # modelo -> (janela, preço de entrada, preço de saída), da API
    closed: frozenset = frozenset()  # seções do painel lateral recolhidas
    # campo de texto, menu e histórico de prompts
    draft: Field = Field()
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

    @property
    def name(self) -> str:
        """Nome da conversa: o que foi dado em /rename, senão a primeira pergunta."""
        first = next((e.text for e in self.entries if e.role == "user"), "")
        return self.title or first.split("\n")[0] or "New conversation"

    def add(self, entry: Entry) -> Chat:
        return self.set(entries=self.entries + (entry,))

    def replace_last(self, entry: Entry) -> Chat:
        return self.set(entries=self.entries[:-1] + (entry,))
