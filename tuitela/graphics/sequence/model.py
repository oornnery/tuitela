"""A sequence as data: participants, messages, replies, notes and framed blocks (loop, alt, opt)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property
from typing import TYPE_CHECKING

from ...render.style import StyleLike, as_style

if TYPE_CHECKING:
    from .layout import SequenceLayout

BLOCK_KINDS = ("loop", "alt", "opt")  # framed groups of steps; "else" splits an "alt", "end" closes the block
MARKER_KINDS = (*BLOCK_KINDS, "else", "end")
STEP_KINDS = ("message", "reply", "note", "stream", *MARKER_KINDS)


@dataclass(frozen=True)
class SequenceStep:
    """A sequence step: message ("message"), reply ("reply"), note ("note", `source` only), two-way stream
    ("stream") or a block marker without participants: "loop", "alt" or "opt" open a block, "else" splits an
    "alt", "end" closes.

        SequenceStep("message", "Client", "API", "GET /users", aside="+0.213", style="$success")
        SequenceStep("loop", text="every minute")

    `aside` is a short text at the left of the ladder (a time, an interval); `detail` a muted line under the arrow
    (an address, a codec); `style` covers the step's text and arrow. A block marker takes none of them and a note no
    detail.
    """

    kind: str
    source: str = ""
    target: str = ""
    text: str = ""
    aside: str = ""
    style: StyleLike = None
    detail: str = ""

    def __post_init__(self) -> None:
        if self.kind not in STEP_KINDS:
            raise ValueError(f"unknown step: {self.kind!r} (options: {', '.join(STEP_KINDS)})")
        if any(not isinstance(text, str) or "\n" in text for text in (self.text, self.aside, self.detail)):
            raise ValueError("a step's text, aside and detail are a single line each")
        as_style(self.style)
        if self.detail and self.kind in ("note", *MARKER_KINDS):
            raise ValueError(f"a {self.kind!r} has no detail")
        if self.kind in MARKER_KINDS:
            self._check_marker()
        else:
            self._check_participants()

    def _check_marker(self) -> None:
        if self.source or self.target:
            raise ValueError(f"a {self.kind!r} marker has no participants")
        if self.aside or self.style is not None:
            raise ValueError(f"a {self.kind!r} marker has no aside and no style")

    def _check_participants(self) -> None:
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("the participant must be a non-empty text")
        if self.kind != "note" and (not isinstance(self.target, str) or not self.target.strip()):
            raise ValueError("the message needs a target")
        if self.kind == "stream" and self.source == self.target:
            raise ValueError("a stream needs two participants")

    @property
    def names(self) -> tuple[str, ...]:
        """The participants this step touches (none for a block marker)."""
        if self.kind in MARKER_KINDS:
            return ()
        return (self.source,) if self.kind == "note" else (self.source, self.target)


@dataclass(frozen=True)
class Sequence:
    """Sequence diagram (ladder): participants at the top and messages in order, top to bottom.

        s = Sequence(("Client", "API")).message("Client", "API", "GET /users").reply("API", "Client", "200")
        s = s.note("API", "cached for 60 s")
        s = s.block("alt", "found").reply("API", "Client", "200").otherwise("missing").reply("API", "Client", "404")
        s = s.end().stream("Client", "API", "events", aside="+0.213", style="$success")

    `message`, `reply`, `note` and `stream` (a two-way line) take `aside=`, a short text at the left of the ladder
    such as a time, and `style=`, for the step's text and arrow; all but `note` also `detail=`, a line under the arrow.
    Blocks (`block("loop" | "alt" | "opt", label)` ... `end()`) frame the steps between them and nest;
    `otherwise(label)` adds a dashed "else" divider to the innermost "alt". A block left open ends at the bottom.
    Calls are solid lines and replies are dashed. A reply closes the last call received by whoever replies,
    and the stretch between the two becomes an activation bar. New participants are added automatically.
    `detail("API", "192.0.2.1")` puts a second line in the box of a participant: an address, a role.
    """

    participants: tuple[str, ...] = ()
    steps: tuple[SequenceStep, ...] = ()
    details: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "participants", tuple(self.participants))
        object.__setattr__(self, "steps", tuple(self.steps))
        for p in self.participants:
            if not isinstance(p, str) or not p.strip() or "\n" in p:
                raise ValueError(f"invalid participant: {p!r} (use single-line text)")
        if len(set(self.participants)) != len(self.participants):
            raise ValueError("repeated participant in the sequence")
        known = set(self.participants)
        object.__setattr__(self, "details", tuple(self.details))
        for who, text in self.details:
            if who not in known or not isinstance(text, str) or "\n" in text:
                raise ValueError(f"invalid detail: {text!r} of {who!r} (a single line, of a participant)")
        for step in self.steps:
            for who in step.names:
                if who not in known:
                    raise ValueError(f"participant {who!r} does not exist in the sequence")
        open_blocks(self.steps)

    def participant(self, *names: str) -> Sequence:
        """New sequence with the participants that did not exist yet (in the given order)."""
        new = tuple(dict.fromkeys(n for n in names if n not in self.participants))
        return replace(self, participants=self.participants + new) if new else self

    def detail(self, participant: str, text: str) -> Sequence:
        """New sequence with `text` under the name of `participant`, in its box ("" takes it out)."""
        others = tuple(pair for pair in self.details if pair[0] != participant)
        return replace(self.participant(participant), details=(*others, (participant, text)) if text else others)

    def _add(self, step: SequenceStep) -> Sequence:
        """One more step that is not a block marker. Only its participants can be new, so the steps already here
        are not checked again: a sequence that grows live would check all of them on every append."""
        grown = self.participant(*step.names)
        new = object.__new__(Sequence)
        object.__setattr__(new, "participants", grown.participants)
        object.__setattr__(new, "steps", (*grown.steps, step))
        object.__setattr__(new, "details", grown.details)
        return new

    def message(self, source: str, target: str, text: str = "", *, aside: str = "", style: StyleLike = None,
                detail: str = "") -> Sequence:
        return self._add(SequenceStep("message", source, target, text, aside, style, detail))

    def reply(self, source: str, target: str, text: str = "", *, aside: str = "", style: StyleLike = None,
              detail: str = "") -> Sequence:
        return self._add(SequenceStep("reply", source, target, text, aside, style, detail))

    def note(self, participant: str, text: str, *, aside: str = "", style: StyleLike = None) -> Sequence:
        return self._add(SequenceStep("note", participant, "", text, aside, style))

    def stream(self, source: str, target: str, text: str = "", *, aside: str = "", style: StyleLike = None,
               detail: str = "") -> Sequence:
        """A two-way line between two participants (`◀═══▶`): media, a socket that stays open."""
        return self._add(SequenceStep("stream", source, target, text, aside, style, detail))

    def block(self, kind: str, label: str = "") -> Sequence:
        """Open a "loop", "alt" or "opt" frame around the next steps (until `end()`)."""
        if kind not in BLOCK_KINDS:
            raise ValueError(f"unknown block: {kind!r} (options: {', '.join(BLOCK_KINDS)})")
        return replace(self, steps=self.steps + (SequenceStep(kind, text=label),))

    def otherwise(self, label: str = "") -> Sequence:
        """The next branch of the innermost open "alt" (drawn as a dashed "else" divider)."""
        return replace(self, steps=self.steps + (SequenceStep("else", text=label),))

    def end(self) -> Sequence:
        """Close the innermost open block."""
        return replace(self, steps=self.steps + (SequenceStep("end"),))

    @cached_property
    def _layouts(self) -> dict[tuple[int, bool, int | None], SequenceLayout]:
        """The layout for each (gap, compact, width) it was drawn with."""
        return {}


def open_blocks(steps: tuple[SequenceStep, ...]) -> tuple[int, ...]:
    """Indices of the blocks still open after `steps`, outermost first. ValueError on a misplaced else/end."""
    stack: list[int] = []
    for i, step in enumerate(steps):
        if step.kind in BLOCK_KINDS:
            stack.append(i)
        elif step.kind == "else" and (not stack or steps[stack[-1]].kind != "alt"):
            raise ValueError("'else' outside an 'alt' block")
        elif step.kind == "end":
            if not stack:
                raise ValueError("'end' without an open block")
            stack.pop()
    return tuple(stack)


def activations(seq: Sequence) -> tuple[tuple[str, int, int], ...]:
    """Activation bars (participant, call step, reply step)."""
    pending: dict[str, list[int]] = {}
    bars = []
    for i, step in enumerate(seq.steps):
        if step.kind == "message" and step.source != step.target:
            pending.setdefault(step.target, []).append(i)
        elif step.kind == "reply" and pending.get(step.source):
            bars.append((step.source, pending[step.source].pop(), i))
    return tuple(bars)
