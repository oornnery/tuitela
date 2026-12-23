"""The agent's memory of a project: the notes it wrote for later conversations, to read and to delete."""

from __future__ import annotations

from functools import partial

from tuitela import Markdown, Viewport, fx

from ..agent.project import forget_note, look, read_note
from .state import Chat, Entry

LEAVE_IT, FORGET_IT = "Close", "Delete the note"
NOTE_ROWS = 14  # of a note in its dialog, before it scrolls


def open_note(m: Chat, name: str):
    body = Viewport(Markdown(read_note(m.root, name)), max_height=NOTE_ROWS, focusable=True)
    return m, fx.choose("", (LEAVE_IT, FORGET_IT), title=name, body=[body], on_pick=partial(picked, name=name))


def picked(m: Chat, option: str, *, name: str):
    if option != FORGET_IT:
        return m
    return m, fx.confirm(f"Delete {name}? The assistant forgets what it says, in every conversation of this project.",
                         title="Delete the note", yes="Delete", danger=True, on_yes=partial(forget, name=name))


def forget(m: Chat, *, name: str) -> Chat:
    try:
        forget_note(m.root, name)
    except OSError as e:
        return m.add(Entry("error", f"could not delete {name}: {e}"))
    return m.set(**look(m.root))


def cmd_memory(m: Chat, _arg: str = ""):
    """/memory: find a note about this project."""
    m = m.set(**look(m.root))
    if not m.notes:
        return m.add(Entry("info", "no notes about this project yet: ask the assistant to remember something"))
    return m, fx.find([(name, name, "") for name in m.notes], title="Memory", on_pick=open_note)
