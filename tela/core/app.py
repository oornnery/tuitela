"""Loop da aplicação no estilo Elm: model -> update(model, msg) -> view(model).

`update` devolve o novo model, ou `(model, cmd)`. Um cmd é:
  - uma função async: roda no event loop; o retorno vira mensagem
  - uma função comum: roda numa thread (não trava a tela); o retorno vira mensagem
  - um gerador async: cada `yield` vira uma mensagem (streaming)
  - uma lista de cmds
  - um efeito de `tela.effects`: send, toast, confirm, prompt, palette, pick_theme
Retornar None de um cmd não gera mensagem.

`subscriptions(model)` devolve as assinaturas ativas (ex.: `[every(0.1, Tick())]`); o App liga e
desliga os timers conforme a lista muda.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import os
import runpy
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any

from ..layout.overlay import Overlay, layers
from ..render.buffer import Buffer, diff
from ..render.export import to_svg
from ..render.node import Node, render
from ..render.style import cell_style, set_border
from ..render.theme import SetTheme, Theme, set_theme
from ..widgets.lists import Toast, Toasts
from .effects import Copy, Effect, Every, OpenDialog, Send, ShowToast, pick_theme
from .keys import Click, Key, KeyParser, MouseMove, Paste, Release, Scroll
from .terminal import open_terminal


class Quit(Exception):
    """Levante dentro de `update` (ou use `quit` num atalho) para encerrar o app."""


def quit(*_: Any) -> Any:
    """Ação de atalho que encerra o app: `keys.bind("q", help="sai")(quit)`."""
    raise Quit


@dataclass(frozen=True, slots=True)
class Resize:
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class _Crash:
    error: BaseException


Cmd = Any


def tick(seconds: float, msg: Any) -> Cmd:
    """Cmd que entrega `msg` depois de `seconds`."""

    async def _tick() -> Any:
        await asyncio.sleep(seconds)
        return msg

    return _tick


def _is_cmd(x: Any) -> bool:
    return x is None or callable(x) or isinstance(x, (list, Effect))


@dataclass(frozen=True, slots=True)
class _ToastGone:
    id: int


Subscriptions = Callable[[Any], Iterable[Every]]
RELOAD_POLL = 0.5


class App:
    Quit = Quit

    def __init__(
        self,
        model: Any,
        update: Callable[[Any, Any], Any],
        view: Callable[[Any], Node],
        *,
        init: Cmd = None,
        subscriptions: Subscriptions | None = None,
        theme: str | Theme = "tokyo-night",
        border: str | None = None,
        mouse: bool = True,
        hover: bool = False,
        background: bool = True,
        quit_on_ctrl_c: bool = True,
        hot_reload: bool = False,
        screenshot_key: str | None = None,
        theme_key: str | None = None,
        alt_screen: bool = True,
        fps: int = 60,
    ) -> None:
        self.model = model
        self.update = update
        self.view = view
        self.init = init
        self.subscriptions = subscriptions
        self.theme = set_theme(theme)
        if border is not None:
            set_border(border)  # padrão de Panel, Modal, diálogos e Box(border=True)
        self.mouse = mouse
        self.hover = hover
        self.background = background
        # False: ctrl+c chega ao update como Key("ctrl+c") (ex.: para pedir confirmação)
        self.quit_on_ctrl_c = quit_on_ctrl_c
        self.hot_reload = hot_reload
        self.screenshot_key = screenshot_key
        self.theme_key = theme_key  # ex.: "ctrl+t" abre o seletor de tema sem código no app
        self.alt_screen = alt_screen
        self.frame_time = 1 / fps
        self._queue: asyncio.Queue = asyncio.Queue()
        self._tasks: set[asyncio.Task] = set()
        self._subs: dict[Every, asyncio.Task] = {}
        self._last: Buffer | None = None
        self._dialog: Any = None
        self._toasts: tuple[Toast, ...] = ()
        self._toast_seq = 0
        self._sync = False  # True no Tester: sem event loop, só efeitos síncronos
        self._term: Any = None
        self.copied: str | None = None  # último texto mandado para a área de transferência

    def run(self) -> Any:
        """Roda até Quit ou ctrl+c e devolve o model final."""
        asyncio.run(self._main())
        return self.model

    # ------------------------------------------------------------ comandos e efeitos

    def _spawn(self, cmd: Cmd) -> None:
        if cmd is None:
            return
        if isinstance(cmd, list):
            for c in cmd:
                self._spawn(c)
            return
        if isinstance(cmd, Effect):
            self._effect(cmd)
            return
        if isinstance(cmd, Every):
            raise TypeError("every() é assinatura: devolva em App(subscriptions=...), não como cmd")
        if self._sync:
            return

        async def runner() -> None:
            if inspect.isasyncgenfunction(cmd):
                async for msg in cmd():
                    if msg is not None:
                        self._queue.put_nowait(msg)
                return
            if inspect.iscoroutinefunction(cmd):
                result = await cmd()
            else:
                result = await asyncio.to_thread(cmd)
            if result is not None:
                self._queue.put_nowait(result)

        self._track(asyncio.ensure_future(runner()))

    def _track(self, task: asyncio.Task) -> None:
        self._tasks.add(task)
        task.add_done_callback(self._task_done)

    def _queue_all(self, events: Iterable[Any]) -> None:
        for event in events:
            self._queue.put_nowait(event)

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        error = None if task.cancelled() else task.exception()
        if error is not None:
            self._queue.put_nowait(_Crash(error))

    def _effect(self, eff: Effect) -> None:
        match eff:
            case Send(msg=msg):
                self._queue.put_nowait(msg)
            case ShowToast():
                self._toast_seq += 1
                tid = self._toast_seq
                self._toasts = self._toasts + (Toast(eff.message, eff.kind, eff.title, tid),)
                if not self._sync:
                    asyncio.get_running_loop().call_later(eff.seconds, self._queue.put_nowait, _ToastGone(tid))
            case OpenDialog(dialog=dialog):
                self._dialog = dialog
            case Copy(text=text):
                self.copied = text
                if self._term is not None:
                    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
                    self._term.write(f"\x1b]52;c;{payload}\x07")

    def notify(self, message: str, kind: str = "info", title: str | None = None) -> None:
        """Mostra um toast de fora do update (ex.: erros do próprio App)."""
        self._effect(ShowToast(message, kind, title))

    def _sync_subscriptions(self) -> None:
        if self.subscriptions is None or self._sync:
            return
        wanted = set(self.subscriptions(self.model))
        for sub in set(self._subs) - wanted:
            self._subs.pop(sub).cancel()
        for sub in wanted - set(self._subs):

            async def loop(sub: Every = sub) -> None:
                while True:
                    await asyncio.sleep(sub.seconds)
                    self._queue.put_nowait(sub.msg)

            self._subs[sub] = asyncio.ensure_future(loop())

    # ------------------------------------------------------------ mensagens

    def _target(self, msg: Any) -> Any:
        """Preenche `target` de eventos de mouse com o id do nó desenhado ali."""
        if isinstance(msg, (Click, Release, Scroll, MouseMove)) and self._last is not None:
            return replace(msg, target=self._last.target_at(msg.x, msg.y))
        return msg

    def _apply(self, msg: Any) -> bool:
        """Processa uma mensagem. Devolve False para encerrar."""
        if isinstance(msg, _Crash):
            raise msg.error
        if isinstance(msg, Key) and msg.name == "ctrl+c" and self.quit_on_ctrl_c:
            return False
        if isinstance(msg, _ToastGone):
            self._toasts = tuple(t for t in self._toasts if t.id != msg.id)
            return True
        if isinstance(msg, Key) and self.screenshot_key and msg.name == self.screenshot_key:
            self._screenshot()
            return True
        if isinstance(msg, Key) and self.theme_key and msg.name == self.theme_key and self._dialog is None:
            self._effect(pick_theme(tag="__theme__"))
            return True
        msg = self._target(msg)
        if self._dialog is not None and isinstance(msg, (Key, Click, Release, Scroll, MouseMove, Paste)):
            self._dialog, out = self._dialog.handle(msg)
            for o in out:
                self._spawn(o) if isinstance(o, Effect) else self._queue.put_nowait(o)
            return True
        if isinstance(msg, SetTheme):
            self.theme = set_theme(msg.theme)
        try:
            result = self.update(self.model, msg)
        except Quit:
            return False
        if isinstance(result, tuple) and len(result) == 2 and _is_cmd(result[1]):
            self.model, cmd = result
            self._spawn(cmd)
        else:
            self.model = result
        return True

    # ------------------------------------------------------------ extras de desenvolvimento

    def _screenshot(self) -> None:
        if self._last is None:
            return
        path = f"tela-{time.strftime('%Y%m%d-%H%M%S')}.svg"
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(to_svg(self._last))
        except OSError as e:
            self.notify(f"could not save: {e}", "error", "Screenshot")
            return
        self.notify(path, "success", "Screenshot saved")

    def _reload(self, path: str) -> None:
        """Executa o arquivo de novo e troca view/update pelas versões novas (o model continua)."""
        old = getattr(self.view, "__globals__", {})
        names = {id(v): k for k, v in old.items()}
        try:
            fresh = runpy.run_path(path, run_name="__tela_reload__")
        except Exception as e:
            self.notify(f"{type(e).__name__}: {e}", "error", "Reload failed")
            return
        for attr in ("view", "update"):
            name = names.get(id(getattr(self, attr)))
            if name and name in fresh:
                setattr(self, attr, fresh[name])
        self.notify(os.path.basename(path), "success", "Reloaded")

    async def _watch(self) -> None:
        try:
            path = inspect.getfile(self.view)
        except TypeError:
            return
        last = os.path.getmtime(path)
        while True:
            await asyncio.sleep(RELOAD_POLL)
            try:
                now = os.path.getmtime(path)
            except OSError:
                continue
            if now != last:
                last = now
                self._reload(path)
                self._queue.put_nowait(_ToastGone(-1))  # força redesenho

    # ------------------------------------------------------------ desenho e loop

    def frame(self, size: tuple[int, int]) -> Buffer:
        """Desenha o model atual (com diálogo e toasts) num buffer, sem terminal."""
        base = cell_style("$fg", "$bg", 0) if self.background else None
        node = self.view(self.model)
        if self._dialog is not None or self._toasts:
            node = layers(  # o diálogo fica por cima dos toasts
                node,
                Overlay(Toasts(self._toasts), align="right", valign="bottom", margin=2) if self._toasts else None,
                self._dialog.view() if self._dialog is not None else None,
            )
        return render(node, *size, base=base)

    def _draw(self, term, prev: Buffer | None, size: tuple[int, int]) -> Buffer:
        buf = self.frame(size)
        out = diff(prev, buf)
        if out:
            # 2026 = synchronized output: o terminal mostra o frame inteiro de uma vez
            term.write("\x1b[?2026h" + out + "\x1b[?2026l")
        self._last = buf
        return buf

    async def _main(self) -> None:
        loop = asyncio.get_running_loop()
        parser = KeyParser()
        with open_terminal(self.alt_screen, self.mouse, self.hover) as term:
            self._term = term
            term.attach(
                loop,
                lambda data: self._queue_all(parser.feed(data)),
                lambda w, h: self._queue.put_nowait(Resize(w, h)),
            )
            try:
                size = term.size()
                self._spawn(self.init)
                self._sync_subscriptions()
                if self.hot_reload:
                    self._track(asyncio.ensure_future(self._watch()))
                prev = self._draw(term, None, size)
                while True:
                    msgs = [await self._queue.get()]
                    # junta o que chegou junto (teclas repetidas, ticks) num frame só
                    deadline = time.monotonic() + self.frame_time / 4
                    while not self._queue.empty() and time.monotonic() < deadline:
                        msgs.append(self._queue.get_nowait())
                    for m in msgs:
                        if isinstance(m, Resize):
                            size = (m.width, m.height)
                            term.write("\x1b[2J")
                            prev = None
                        if isinstance(m, SetTheme):
                            prev = None
                        if not self._apply(m):
                            return
                    self._sync_subscriptions()
                    prev = self._draw(term, prev, size)
            finally:
                term.detach()
                for t in [*self._tasks, *self._subs.values()]:
                    t.cancel()
