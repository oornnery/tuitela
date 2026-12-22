"""Development extras of the App: screenshots, recordings and hot reload (a mixin of `App`)."""

from __future__ import annotations

import asyncio
import inspect
import os
import runpy
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..render.buffer import Buffer, diff
from ..render.export import save_frame
from ..render.options import ToastKind
from ..render.record import Recorder
from .cues import Clock

RELOAD_POLL = 0.5  # seconds between two checks of the app's file


def stamped(suffix: str) -> str:
    """A file name with the current time: tuitela-20250101-120000.svg."""
    return f"tuitela-{time.strftime('%Y%m%d-%H%M%S')}{suffix}"


class Dev:
    """Mixin of `App`. The App provides `view`, `update`, `_last` (the last frame), `_size`, `notify` and
    `_wake` (draw again soon)."""

    view: Callable
    update: Callable
    _last: Buffer | None
    _size: tuple[int, int]
    _recorder: Recorder | None
    _clock: Clock

    def notify(self, message: str, kind: ToastKind = "info", title: str | None = None) -> None:
        raise NotImplementedError

    def _wake(self) -> None:
        raise NotImplementedError

    def _screenshot(self, path: str | Path | None = None) -> None:
        """Save the frame on screen: to `path` (`fx.screenshot`, quiet: a toast would show in the app's next
        screenshot), or under a stamped name with a toast (the screenshot key). A failure always shows a toast."""
        if self._last is None:
            self.notify("nothing drawn yet", "error", "Screenshot")
            return
        try:
            saved = save_frame(self._last, stamped(".svg") if path is None else path)
        except OSError as e:
            self.notify(f"could not save: {e}", "error", "Screenshot")
            return
        if path is None:
            self.notify(str(saved), "success", "Screenshot saved")

    def _toggle_recording(self) -> None:
        if self._recorder is not None:
            path = self._recorder.path
            self._stop_recording()
            self.notify(str(path), "success", "Recording saved")
            return
        self._start_recording(stamped(".cast"))

    def _start_recording(self, path: str | Path) -> None:
        try:
            self._recorder = Recorder(path, self._size, self._clock.now)
        except OSError as e:
            self.notify(f"could not record: {e}", "error", "Recording")
            return
        if self._last is not None:
            self._recorder.write("\x1b[2J\x1b[H" + diff(None, self._last))  # start from the full frame

    def _stop_recording(self) -> None:
        if self._recorder is not None:
            self._recorder.close()
            self._recorder = None

    def _reload(self, path: str) -> None:
        """Run the file again and swap view/update for the new versions (the model stays)."""
        old: dict[str, Any] = getattr(self.view, "__globals__", {})
        names = {id(v): k for k, v in old.items()}
        try:
            fresh = runpy.run_path(path, run_name="__tela_reload__")
        except Exception as e:  # noqa: BLE001 - a broken module during hot reload keeps the app running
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
                self._wake()
