"""`Focus`: qual parte da tela recebe as teclas. Modelo imutável, como o resto do estado.

    class Tela(Model):
        focus: Focus = Focus(("lista", "busca"))

    update.focus("focus")          # tab/shift+tab e clique no id trocam o foco
    m.focus.is_on("busca")         # na view
"""

from __future__ import annotations

from .state import Model


class Focus(Model):
    """Nomes focáveis, em ordem, e o que tem o foco agora (o primeiro, se `current` ficar vazio)."""

    names: tuple[str, ...]
    current: str = ""

    def __post_init__(self) -> None:
        names = tuple(self.names)
        if not names:
            raise ValueError("Focus precisa de pelo menos um nome")
        if len(set(names)) != len(names):
            raise ValueError(f"Focus com nome repetido: {', '.join(names)}")
        current = self.current or names[0]
        if current not in names:
            raise ValueError(f"foco desconhecido: {current!r} (opções: {', '.join(names)})")
        object.__setattr__(self, "names", names)  # normaliza na construção, antes de alguém ver o objeto
        object.__setattr__(self, "current", current)

    @property
    def index(self) -> int:
        return self.names.index(self.current)

    def is_on(self, name: str) -> bool:
        return self.current == name

    def to(self, name: str) -> Focus:
        if name not in self.names:
            raise ValueError(f"foco desconhecido: {name!r} (opções: {', '.join(self.names)})")
        return self.set(current=name)

    def next(self) -> Focus:
        return self.set(current=self.names[(self.index + 1) % len(self.names)])

    def prev(self) -> Focus:
        return self.set(current=self.names[(self.index - 1) % len(self.names)])
