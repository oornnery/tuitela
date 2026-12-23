"""Conversations that write to each other: the harness gives the agent `list_peers` and `send_message`, and `Office`
connects them to the conversations open in the app. A message reaches an agent as data another agent wrote, never as
the user's words."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import NAMESPACE_OID, uuid5

from pydantic_ai_harness.peers import LocalPeerInbox, PeerDelivery, PeerInfo, PeerMessage, PeerSender

from .bridge import Bridge


@dataclass(frozen=True)
class Peer:
    """An open conversation, as the others see it."""

    info: PeerInfo
    inbox: LocalPeerInbox


@dataclass(frozen=True)
class WhoIsOpen:
    """The agent wants the other conversations: `future` receives them, a tuple of `Peer`."""

    run: int
    future: asyncio.Future = field(compare=False)


@dataclass(frozen=True)
class Mailed:
    """The agent of `run` wrote to conversation `to`; the message is in its inbox."""

    run: int
    to: int
    text: str


@dataclass(frozen=True)
class MailWaiting:
    """Conversation `number` has messages its agent has not read."""

    number: int


def handle(number: int) -> str:
    """The name of a conversation among agents: two can have the same title."""
    return f"chat-{number}"


class Office:
    """The connection of one conversation to the others (a harness `PeerConnection`)."""

    def __init__(self, bridge: Bridge, number: int, root: Path) -> None:
        self.bridge = bridge
        self.me = PeerSender(id=str(number), handle=handle(number), workspace=str(root))

    async def _open(self) -> tuple[Peer, ...]:
        future = asyncio.get_running_loop().create_future()
        await self.bridge.queue.put(WhoIsOpen(self.bridge.run, future))
        return await future or ()

    async def peers(self) -> list[PeerInfo]:
        return [p.info for p in await self._open()]

    async def send(self, recipient: str, text: str, *, key: str, reply_to: str | None = None) -> PeerDelivery:
        there = next((p for p in await self._open() if p.info.id == recipient), None)
        if there is None:
            raise LookupError(recipient)
        message = PeerMessage(id=uuid5(NAMESPACE_OID, key).hex, sender=self.me, recipient=recipient, text=text,
                              sent_at=datetime.now(timezone.utc), reply_to=reply_to)
        delivery = await there.inbox.receive(message)
        if delivery.status != "refused":
            await self.bridge.queue.put(Mailed(self.bridge.run, int(recipient), text))
        return delivery


def look_at_mail(number: int, inbox: LocalPeerInbox):
    """Cmd: say so when conversation `number` has messages nobody read."""

    async def look() -> MailWaiting | None:
        return MailWaiting(number) if await inbox.pending() else None

    return look
