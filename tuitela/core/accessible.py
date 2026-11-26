"""Accessible mode: what a screen reader can follow. Instead of a full-screen frame drawn with cursor moves, the App
writes plain lines: the rows of the screen that changed (borders and other drawing characters left out), each new
toast once, and the focused widget when the focus moves.

    App(model, update, view, accessible=True)      # or TUITELA_ACCESSIBLE=1 in the environment
"""

from __future__ import annotations

import os
from collections.abc import Hashable, Sequence
from typing import Any

from ..render.buffer import Buffer

ACCESSIBLE_ENV = "TUITELA_ACCESSIBLE"
OFF = ("", "0", "false", "no")
DRAWING = range(0x2500, 0x25A0)  # box drawing and block elements: borders, rules, bars and scrollbars
NEWLINE = "\r\n"  # the terminal is in raw mode: a line feed alone does not go back to the first column
_BLANKS = dict.fromkeys(DRAWING, " ")


def wanted(option: bool | None) -> bool:
    """The App's `accessible` option; None reads TUITELA_ACCESSIBLE (on unless empty, 0, false or no)."""
    if option is not None:
        return option
    return os.environ.get(ACCESSIBLE_ENV, "").strip().lower() not in OFF


def plain(text: str) -> str:
    """`text` without drawing characters and with single spaces: what is worth reading aloud."""
    return " ".join(text.translate(_BLANKS).split())


def rows(buf: Buffer) -> tuple[str, ...]:
    return tuple(plain(line) for line in buf.lines())


def changed(old: Sequence[str], new: Sequence[str]) -> list[str]:
    """The rows of `new` that are not empty and differ from the same row of `old`."""
    return [row for i, row in enumerate(new) if row and (i >= len(old) or old[i] != row)]


def focused_text(buf: Buffer, focus: Hashable | None) -> str:
    """The text drawn by the focused widget."""
    for key, _node, rect, _path in buf.widgets:
        if key == focus:
            lines = ("".join(buf.chars[y * buf.w + rect.x : y * buf.w + rect.x + rect.w])
                     for y in range(max(0, rect.y), min(buf.h, rect.y + rect.h)))
            return plain(" ".join(lines))
    return ""


def _toast_line(toast: Any) -> str:
    title = f"{toast.title}: " if toast.title else ""
    return plain(f"{toast.kind}: {title}{toast.message}")


class Linear:
    """The accessible output of an App: one call per frame, it remembers the toasts said and the focus."""

    def __init__(self) -> None:
        self._toasts: frozenset[int] = frozenset()
        self._focus: Hashable | None = None

    def frame(self, prev: Buffer | None, buf: Buffer, focus: Hashable | None, toasts: Sequence[Any]) -> str:
        """The lines to write for `buf`, drawn after `prev` (None: the first frame, or a redraw: all of it)."""
        same_size = prev is not None and (prev.w, prev.h) == (buf.w, buf.h)
        lines = changed(rows(prev) if prev is not None and same_size else (), rows(buf))
        lines += [_toast_line(t) for t in toasts if t.id not in self._toasts]
        self._toasts = frozenset(t.id for t in toasts)
        if focus != self._focus:
            self._focus = focus
            text = focused_text(buf, focus)
            if text:
                lines.append(f"focus: {text}")
        return "".join(line + NEWLINE for line in lines)
