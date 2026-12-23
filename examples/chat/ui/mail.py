"""Messages between the open conversations: who can be written to, what arrived, and waking the one that got it."""

from __future__ import annotations

from ..agent.mail import Mailed, MailWaiting, Peer, PeerInfo, WhoIsOpen, handle, look_at_mail
from .chats import switch
from .state import NEEDS_INPUT, Chat, Entry, Talk
from .turns import begin

WAKE_LIMIT = 5  # turns in a row that messages can start in a conversation, so two agents never go on forever
WAKE_PROMPT = "Another agent wrote to you: read the message, do what makes sense, and answer it if it needs an answer."
WAITING = "messages from other chats wait here: the agent reads them after it answers your next message"


def peer(t: Talk) -> Peer:
    status = "waiting" if t.status == NEEDS_INPUT else "running" if t.busy else "idle"
    return Peer(PeerInfo(id=str(t.number), handle=handle(t.number), title=t.name, workspace=str(t.root),
                         branch=t.branch, status=status, waiting_for=t.asks[0][1].title if t.asks else ""), t.inbox)


def who_is_open(m: Chat, msg: WhoIsOpen) -> Chat:
    """Side effect on purpose: answers the agent that waits for the list."""
    if not msg.future.done():
        msg.future.set_result(tuple(peer(t) for t in m.talks if t.number != m.number))
    return m


def mailed(m: Chat, msg: Mailed):
    """The message shows in the conversation it was sent to, which is not the one on the screen."""
    there = next((t for t in m.others if t.number == msg.to), None)
    if there is None:
        return m
    m = m.set(others=tuple(t.add(Entry("peer", msg.text, m.name)) if t is there else t for t in m.others))
    return m, look_at_mail(there.number, there.inbox)


def mail_waiting(m: Chat, msg: MailWaiting):
    """An idle agent wakes to read its messages; one that is working does it when its answer ends."""
    there = switch(m, msg.number)
    if there.number != msg.number or there.busy or not there.ready:
        return m
    if there.woken >= WAKE_LIMIT:
        said = bool(there.entries) and there.entries[-1].text == WAITING
        return m if said else switch(there.add(Entry("info", WAITING)), m.number)
    there, answer = begin(there.set(woken=there.woken + 1), WAKE_PROMPT, guest=True)
    return switch(there, m.number), answer
