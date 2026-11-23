"""`Resource`: um dado que chega depois (carregando, pronto ou falhou) e `load`, o cmd que o busca.

    class Tela(Model):
        users: Resource = Resource.loading()

    return m, load(buscar_usuarios, "users")       # roda numa thread; chega Loaded("users", resource)

    @update.on(Loaded, tag="users")
    def chegou(m, msg): return m.set(users=msg.resource)

    m.users.is_loading / m.users.value / m.users.error   # na view
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any

from .state import Model

LOADING = "loading"
READY = "ready"
FAILED = "failed"
_STATUSES = (LOADING, READY, FAILED)


class Resource(Model):
    status: str = LOADING
    data: Any = None
    reason: str = ""

    def __post_init__(self) -> None:
        if self.status not in _STATUSES:
            raise ValueError(f"Resource: estado inválido {self.status!r} (opções: {', '.join(_STATUSES)})")

    @classmethod
    def loading(cls) -> Resource:
        return cls(LOADING)

    @classmethod
    def ready(cls, value: Any) -> Resource:
        return cls(READY, data=value)

    @classmethod
    def failed(cls, error: str) -> Resource:
        return cls(FAILED, reason=error)

    @property
    def is_loading(self) -> bool:
        return self.status == LOADING

    @property
    def value(self) -> Any:
        """O dado, quando pronto; None enquanto carrega ou se falhou."""
        return self.data if self.status == READY else None

    @property
    def error(self) -> str | None:
        """A mensagem de erro, quando falhou; None nos outros estados."""
        return self.reason if self.status == FAILED else None


@dataclass(frozen=True)
class Loaded:
    """Mensagem entregue quando o `load` termina, com sucesso ou não."""

    tag: Hashable
    resource: Resource


def load(fn: Callable[[], Any], tag: Hashable) -> Callable[[], Loaded]:
    """Cmd que roda `fn` (função comum: o App a roda numa thread) e entrega `Loaded(tag, resource)`.

    Uma exceção em `fn` não derruba o app: vira `Resource.failed(mensagem)`.
    """
    if not callable(fn):
        raise ValueError(f"load: passe uma função sem argumentos, não {type(fn).__name__}")

    def run() -> Loaded:
        try:
            return Loaded(tag, Resource.ready(fn()))
        except Exception as e:
            return Loaded(tag, Resource.failed(str(e) or type(e).__name__))

    return run
