"""Several conversations at once. One is on the screen (the fields of `Chat`); the others wait in `Chat.others`,
and their agents go on: `elsewhere` gives each message to the conversation it belongs to."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import fields
from pathlib import Path
from typing import Any

from tuitela import fx

from ..agent.background import STOP, command_tool
from ..agent.bridge import Ask
from ..agent.config import git_branch
from ..agent.store import new_session_id, saved_projects, session_saved
from ..agent.stream import Compacted, Done, Failed
from .requests import request_dialog, settle
from .state import FAILED, NEEDS_INPUT, WORKING, Chat, Entry, Talk, counted

TALK_FIELDS = tuple(f.name for f in fields(Talk))
TOAST_KINDS = {NEEDS_INPUT: "warning", FAILED: "error"}
OTHER_FOLDER = ""  # the row of the project picker that opens a field for a path


def switch(m: Chat, number: int) -> Chat:
    """Put conversation `number` on the screen; the current one takes its place among the others."""
    there = next((t for t in m.others if t.number == number), None)
    if there is None:
        return m
    here = Talk(**{name: getattr(m, name) for name in TALK_FIELDS})
    others = tuple(here if t.number == number else t for t in m.others)
    return m.set(**{name: getattr(there, name) for name in TALK_FIELDS}, others=others)


def new_run(m: Chat) -> Chat:
    """The conversation on the screen gets a run no other has or had: what its old one still sends is dropped."""
    run = 1 + max(m.run_seq, m.run)
    return m.set(run=run, run_seq=run)


def elsewhere(m: Chat, there: Talk, msg: Any, update: Callable[[Chat, Any], Any]):
    """A message of an agent whose conversation is not on the screen: that conversation takes it, and a toast says
    when it needs you or ends. A request waits there: its dialog opens with the conversation."""
    result = update(switch(m, there.number), msg)
    moved, effects = result if isinstance(result, tuple) else (result, None)
    ended = isinstance(msg, (Done, Failed, Compacted))
    if ended:
        moved = moved.set(unseen=True)
    news = fx.toast(moved.name, TOAST_KINDS.get(moved.status, "success"), moved.status)
    back = switch(moved, m.number)
    tell = isinstance(msg, Ask) or ended
    cmds = [] if isinstance(msg, Ask) else [effects]  # the dialog of a request opens with its conversation
    return back, [*cmds, news] if tell else cmds


def open_chat(m: Chat, number: int):
    """Go to a conversation; what its agent asked while you were away opens now."""
    if number == m.number:
        return m
    m = switch(m, number).set(unseen=False, menu=0, hist_pos=-1)
    return m, [fx.focus("draft"), *(request_dialog(aid, request) for aid, request in m.asks)]


def step(m: Chat, by: int):
    numbers = [t.number for t in m.talks]
    return open_chat(m, numbers[(numbers.index(m.number) + by) % len(numbers)])


def previous_chat(m: Chat):
    """previous chat"""
    return step(m, -1)


def next_chat(m: Chat):
    """next chat"""
    return step(m, 1)


def fresh_session(m: Chat) -> str:
    """The name of the file of a new conversation: two opened in the same second get different ones."""
    taken = {t.session for t in (m, *m.others)}
    base = session = new_session_id()
    n = 1
    while session in taken or session_saved(session):
        n += 1
        session = f"{base}-{n}"
    return session


def new_talk(m: Chat, root: Path) -> Chat:
    """An empty conversation in the folder `root`, on the screen, with the model of the current one. It asks before
    it writes, whatever the current one does."""
    here = Talk(**{name: getattr(m, name) for name in TALK_FIELDS})
    number = 1 + max(t.number for t in (m, *m.others))
    talk = Talk(number=number, root=root, branch=git_branch(root), model=m.model, effort=m.effort,
                session=fresh_session(m))
    return m.set(**{name: getattr(talk, name) for name in TALK_FIELDS}, others=(*m.others, here), menu=0, hist_pos=-1)


def blank(m: Chat) -> bool:
    """Nothing said yet: the conversation can become another one."""
    return m.idle and not m.entries and not m.history


def cmd_new(m: Chat, _arg: str = ""):
    """new chat"""
    return m if blank(m) else (new_talk(m, m.root), fx.focus("draft"))


# ---------------------------------------------------------------- finding and closing


def cmd_chats(m: Chat, _arg: str = ""):
    """find a chat"""
    rows = [(t.name, str(t.number), f"{t.root.name} · {t.status}") for t in m.talks]
    return m, fx.find(rows, title="Chats", on_pick=picked_chat)


def picked_chat(m: Chat, number: str):
    return open_chat(m, int(number))


def cmd_close(m: Chat, _arg: str = ""):
    """/close: take the conversation off the list. It stays saved; what still runs in it is stopped, so it asks."""
    if m.idle and not m.commands:
        return close(m)
    lost = [] if m.idle else ["The answer being written is lost."]
    if m.commands:
        lost.append(f"{counted(len(m.commands), 'background command')} will be stopped.")
    return m, fx.confirm(" ".join([*lost, "The rest stays saved in /resume."]), title="Close the chat?",
                         yes="Stop and close", danger=True, on_yes=close)


def close(m: Chat):
    if m.token is not None:
        m.token.cancel()  # side effect on purpose: stops the stream in progress
    for _, request in m.asks:
        settle(request)
    if m.term is not None and m.term.running:
        m.term.hangup()
    stop = [command_tool(c.root, STOP, c.id) for c in m.commands]
    number = m.number
    before = [t.number for t in m.talks if t.number < number] or [t.number for t in m.others]
    m = switch(m, before[-1] if before[-1] < number else before[0]) if before else new_talk(m, m.root)
    m = m.set(others=tuple(t for t in m.others if t.number != number), unseen=False)
    return m, [*stop, fx.focus("draft"), *(request_dialog(aid, request) for aid, request in m.asks)]


# ---------------------------------------------------------------- projects


def projects(m: Chat) -> tuple[Path, ...]:
    """The folders of the open conversations, then those of the saved ones."""
    return tuple(dict.fromkeys((*(t.root for t in m.talks), *saved_projects())))


def moved_to(m: Chat, root: Path) -> Chat:
    """An empty conversation in another folder. What you allowed was for the folder it leaves."""
    if root == m.root:
        return m
    if m.term is not None and m.term.running:
        m.term.hangup()
    return m.set(root=root, branch=git_branch(root), mode="read-only", remembered=set(), term=None, term_open=False)


def cmd_project(m: Chat, arg: str = ""):
    """/project folder: a conversation in another folder. Without one, pick a folder used before or type a path."""
    if arg:
        return open_project(m, arg)
    rows = [(p.name or str(p), str(p), str(p)) for p in projects(m)]
    rows.append(("Another folder…", OTHER_FOLDER, "type its path"))
    return m, fx.find(rows, title="Projects", on_pick=picked_project)


def picked_project(m: Chat, path: str):
    if path == OTHER_FOLDER:
        return m, fx.prompt("Folder", title="Open a project", text=str(m.root), on_submit=open_project)
    return open_project(m, path)


def open_project(m: Chat, path: str):
    """The agent's tools work only inside the folder, so an empty conversation moves there and one that has
    started stays where it is: a new one opens."""
    try:
        root = (m.root / Path(path.strip()).expanduser()).resolve()
        found = root.is_dir()
    except (OSError, RuntimeError, ValueError):  # a user that does not exist (~name), a loop of links, a bad name
        found = False
    if not found:
        return m.add(Entry("error", f"not a folder: {path.strip()}"))
    if blank(m):
        return moved_to(m, root), fx.focus("draft")
    return new_talk(m, root), fx.focus("draft")


# ---------------------------------------------------------------- summary


def summary(m: Chat) -> str:
    """"3 chats · 1 needs input · 1 working": what a screen without the list shows."""
    count = Counter(t.status for t in m.talks)
    needs, working = count[NEEDS_INPUT], count[WORKING]
    parts = [counted(len(m.talks), "chat")]
    parts += [f"{needs} {'needs' if needs == 1 else 'need'} input"] if needs else []
    return " · ".join(parts + ([f"{working} working"] if working else []))
