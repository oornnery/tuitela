"""Ajudas para testar apps sem terminal: apertar teclas e comparar snapshots.

    m = press(update, Model(), "a", "l", "e", "i", "t", "e", "enter")
    assert_snapshot(view(m), 60, 12, Path(__file__).parent / "snapshots" / "todo.txt")

    t = Tester(App(Model(), update, view))     # o App inteiro: diálogos, toasts, send()
    t.press("ctrl+c", "enter"); t.click("salvar"); assert "salvo" in t.screen()

Para regravar os snapshots: TELA_UPDATE_SNAPSHOTS=1 pytest
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .core.app import Quit, _is_cmd
from .core.keys import Click, Key
from .render.buffer import diff
from .render.node import Node, render, render_to_string


def press(update: Callable[[Any, Any], Any], model: Any, *keys: str | Any) -> Any:
    """Aplica teclas (str) ou mensagens em sequência. Cmds são ignorados; Quit para."""
    for k in keys:
        msg = Key(k) if isinstance(k, str) else k
        try:
            result = update(model, msg)
        except Quit:
            return model
        if isinstance(result, tuple) and len(result) == 2 and _is_cmd(result[1]):
            result = result[0]
        model = result
    return model


def assert_snapshot(node: Node, width: int, height: int, path: str | Path, *, colors: bool = False) -> None:
    """Compara o texto renderizado com o arquivo. Cria o arquivo se não existir.

    `colors=True` grava o frame com as sequências ANSI (pega mudança de cor e estilo também).
    """
    path = Path(path)
    got = (diff(None, render(node, width, height)) if colors else render_to_string(node, width, height)) + "\n"
    if os.environ.get("TELA_UPDATE_SNAPSHOTS") or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(got, encoding="utf-8")
        return
    expected = path.read_text(encoding="utf-8")
    if got != expected:
        raise AssertionError(f"snapshot diferente: {path}\n--- esperado\n{expected}--- obtido\n{got}")


class Tester:
    """Dirige um App sem terminal. Processa efeitos (diálogos, toasts, send) na hora;
    cmds assíncronos (tick, funções) não rodam."""

    __test__ = False  # o pytest não deve tratar esta classe como teste

    def __init__(self, app, size: tuple[int, int] = (100, 30)) -> None:
        self.app = app
        self.size = size
        self.running = True
        app._sync = True
        self._redraw()

    @property
    def model(self) -> Any:
        return self.app.model

    @property
    def dialog(self) -> Any:
        return self.app._dialog

    @property
    def toasts(self) -> list[str]:
        return [t.message for t in self.app._toasts]

    def _redraw(self) -> None:
        self.app._last = self.app.frame(self.size)

    def send(self, msg: Any) -> Tester:
        pending = [msg]
        while pending and self.running:
            self.running = self.app._apply(pending.pop(0))
            while not self.app._queue.empty():
                pending.append(self.app._queue.get_nowait())
            self._redraw()
        return self

    def press(self, *keys: str) -> Tester:
        for k in keys:
            self.send(Key(k))
        return self

    def type(self, text: str) -> Tester:
        return self.press(*text)

    def click(self, target: Any) -> Tester:
        """Clica no primeiro ponto do nó com esse `id` (precisa estar na tela)."""
        for t, r in self.app._last.regions:
            if t == target:
                return self.send(Click(r.x, r.y))
        raise AssertionError(f"alvo não está na tela: {target!r}")

    def screen(self) -> str:
        return "\n".join(self.app._last.lines())
