"""The files the agent changed: the diff of each one, and the way to its text in the editor."""

from __future__ import annotations

from functools import lru_cache, partial

from tuitela import Clickable, Col, Row, Text, Viewport, fx

from .bench.update import cmd_edit
from .state import Chat, Edit, Entry

LEAVE_IT, OPEN_IT = "Close", "Open the file"
DIFF_WIDTH = 100
DIFF_ROWS = 16  # of the diff in the dialog, before it scrolls
COLORS = {"@": "$secondary", "+": "$success", "-": "$error"}  # by the sign of a line


@lru_cache(maxsize=256)  # the panel asks at each frame
def counts(diff: str) -> tuple[int, int]:
    """(added, removed) lines of a diff."""
    lines = diff.split("\n")
    return sum(line.startswith("+") for line in lines), sum(line.startswith("-") for line in lines)


def summed(diff: str) -> tuple:
    added, removed = counts(diff)
    return ((f" +{added}", "$success"), (f" -{removed}", "$error")) if added or removed else ((" changed", "$muted"),)


def change_row(e: Edit):
    name = Text(e.path, style="$fg" if e.seen else "bold $fg", wrap=False, grow=1)
    row = Row(name, Text(*summed(e.diff), wrap=False))
    return Clickable(row, on_click=open_change, value=e.path, key=("change", e.path), tip="see what changed")


def diff_line(line: str) -> Text:
    return Text(line, style=COLORS.get(line[:1], "$muted"), wrap=False)


def open_change(m: Chat, path: str):
    """The diff of a file; looking at it is what "Ready for review" waits for."""
    edit = next((e for e in m.edits if e.path == path), None)
    if edit is None:
        return m
    m = m.set(edits=tuple(e.set(seen=True) if e is edit else e for e in m.edits))
    lines = map(diff_line, edit.diff.split("\n")) if edit.diff else [Text("no line changed", style="$muted")]
    body = Viewport(Col(*lines), max_height=DIFF_ROWS, focusable=True)
    title = path + "".join(text for text, _ in summed(edit.diff))
    return m, fx.choose("", (LEAVE_IT, OPEN_IT), title=title, body=[body], on_pick=partial(picked, path=path))


def picked(m: Chat, option: str, *, path: str):
    return cmd_edit(m, path) if option == OPEN_IT else m


def cmd_changes(m: Chat, _arg: str = ""):
    """/changes: find a file the agent changed in this conversation."""
    if not m.edits:
        return m.add(Entry("info", "the assistant changed no files in this conversation"))
    rows = [(e.path, e.path, "" if e.seen else "new") for e in reversed(m.edits)]
    return m, fx.find(rows, title="Changes", on_pick=open_change)
