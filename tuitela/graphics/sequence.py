"""Sequence diagrams: participants, messages, replies, notes and framed blocks (loop, alt, opt)."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import UNSET
from ..render.style import BORDERS, Style
from ..render.text import str_width
from .graphview import ARROWS, BORDER_STYLE, EDGE_STYLE, LABEL_STYLE, E, Pickable, W

# ---------------------------------------------------------------- sequence diagram

BLOCK_KINDS = ("loop", "alt", "opt")  # framed groups of steps; "else" splits an "alt", "end" closes the block
MARKER_KINDS = (*BLOCK_KINDS, "else", "end")
STEP_KINDS = ("message", "reply", "note", *MARKER_KINDS)
PARTICIPANT_PAD = 1  # space inside the participant box
PARTICIPANT_GAP = 2  # minimum space between neighbouring boxes (wider where block frames run between them)
MESSAGE_PAD = 2  # space between the message text and the lifelines
NOTE_PAD = 1  # space inside the note
SELF_LOOP_WIDTH = 3  # "├─┐" of a message to itself
HEAD_ROWS = 3  # participant boxes
MESSAGE_ROWS = 2  # text and arrow
SELF_ROWS = 4  # spacing and the three-row loop
NOTE_ROWS = 4  # spacing and the three-row box
TAIL_ROWS = 1  # lifeline after the last step
MARKER_ROWS = 1  # frame top, "else" divider or frame bottom
SEQUENCE_CACHE = 64

LIFELINE_STYLE = Style(fg="$border")
ACTIVE_STYLE = Style(fg="$primary")
NOTE_STYLE = Style(fg="$fg", bg="$surface")
BLOCK_STYLE = Style(fg="$secondary", bold=True)


@dataclass(frozen=True)
class SequenceStep:
    """A sequence step: message ("message"), reply ("reply"), note ("note", `source` only) or a block
    marker without participants: "loop", "alt" or "opt" open a block, "else" splits an "alt", "end" closes.

        SequenceStep("message", "Client", "API", "GET /users")
        SequenceStep("loop", text="every minute")
    """

    kind: str
    source: str = ""
    target: str = ""
    text: str = ""

    def __post_init__(self) -> None:
        if self.kind not in STEP_KINDS:
            raise ValueError(f"unknown step: {self.kind!r} (options: {', '.join(STEP_KINDS)})")
        if not isinstance(self.text, str) or "\n" in self.text:
            raise ValueError("a step's text is a single line")
        if self.kind in MARKER_KINDS:
            if self.source or self.target:
                raise ValueError(f"a {self.kind!r} marker has no participants")
            return
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("the participant must be a non-empty text")
        if self.kind != "note" and (not isinstance(self.target, str) or not self.target.strip()):
            raise ValueError("the message needs a target")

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
        s = s.end()

    Blocks (`block("loop" | "alt" | "opt", label)` ... `end()`) frame the steps between them and nest;
    `otherwise(label)` adds a dashed "else" divider to the innermost "alt". A block left open ends at the bottom.
    Calls are solid lines and replies are dashed. A reply closes the last call received by whoever replies,
    and the stretch between the two becomes an activation bar. New participants are added automatically.
    """

    participants: tuple[str, ...] = ()
    steps: tuple[SequenceStep, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "participants", tuple(self.participants))
        object.__setattr__(self, "steps", tuple(self.steps))
        for p in self.participants:
            if not isinstance(p, str) or not p.strip() or "\n" in p:
                raise ValueError(f"invalid participant: {p!r} (use single-line text)")
        if len(set(self.participants)) != len(self.participants):
            raise ValueError("repeated participant in the sequence")
        known = set(self.participants)
        for step in self.steps:
            for who in step.names:
                if who not in known:
                    raise ValueError(f"participant {who!r} does not exist in the sequence")
        open_blocks(self.steps)

    def participant(self, *names: str) -> Sequence:
        """New sequence with the participants that did not exist yet (in the given order)."""
        new = tuple(dict.fromkeys(n for n in names if n not in self.participants))
        return replace(self, participants=self.participants + new) if new else self

    def _add(self, step: SequenceStep) -> Sequence:
        grown = self.participant(*step.names)
        return replace(grown, steps=grown.steps + (step,))

    def message(self, source: str, target: str, text: str = "") -> Sequence:
        return self._add(SequenceStep("message", source, target, text))

    def reply(self, source: str, target: str, text: str = "") -> Sequence:
        return self._add(SequenceStep("reply", source, target, text))

    def note(self, participant: str, text: str) -> Sequence:
        return self._add(SequenceStep("note", participant, "", text))

    def block(self, kind: str, label: str = "") -> Sequence:
        """Open a "loop", "alt" or "opt" frame around the next steps (until `end()`)."""
        if kind not in BLOCK_KINDS:
            raise ValueError(f"unknown block: {kind!r} (options: {', '.join(BLOCK_KINDS)})")
        return self._add(SequenceStep(kind, text=label))

    def otherwise(self, label: str = "") -> Sequence:
        """The next branch of the innermost open "alt" (drawn as a dashed "else" divider)."""
        return replace(self, steps=self.steps + (SequenceStep("else", text=label),))

    def end(self) -> Sequence:
        """Close the innermost open block."""
        return replace(self, steps=self.steps + (SequenceStep("end"),))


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
    pending: dict[str, tuple[int, ...]] = {}
    bars = []
    for i, step in enumerate(seq.steps):
        if step.kind == "message" and step.source != step.target:
            pending[step.target] = (*pending.get(step.target, ()), i)
        elif step.kind == "reply" and pending.get(step.source):
            *rest, start = pending[step.source]
            pending[step.source] = tuple(rest)
            bars.append((step.source, start, i))
    return tuple(bars)


@dataclass(frozen=True)
class SequenceLayout:
    """Geometry of a sequence: center and width of each participant and row of each step."""

    centers: tuple[int, ...]
    widths: tuple[int, ...]
    rows: tuple[int, ...]
    width: int
    height: int
    frames: tuple[SequenceFrame, ...] = ()


@dataclass(frozen=True)
class SequenceFrame:
    """Box of a block: its kind and label, rows (top, bottom), columns (left, right) and "else" dividers."""

    kind: str
    label: str
    top: int
    bottom: int
    left: int
    right: int
    dividers: tuple[tuple[int, str], ...] = ()


def _caption(kind: str, label: str) -> str:
    return f" {kind} {label} " if label else f" {kind} "


def _reach(seq: Sequence, widths: list[int]) -> tuple[list[int], list[int]]:
    """How much each participant takes left and right of its lifeline (box, notes, loops)."""
    left = [w // 2 for w in widths]
    right = [w - w // 2 - 1 for w in widths]
    index = {p: i for i, p in enumerate(seq.participants)}
    for step in seq.steps:
        if not step.names:
            continue
        i, size = index[step.source], str_width(step.text)
        if step.kind == "note":
            note = size + 2 * (NOTE_PAD + 1)
            left[i], right[i] = max(left[i], note // 2), max(right[i], note - note // 2 - 1)
        elif step.source == step.target:
            right[i] = max(right[i], SELF_LOOP_WIDTH + 1 + size)
    return left, right


def _centers(seq: Sequence, widths: list[int], margin: int) -> tuple[list[int], int]:
    """Lifeline columns and total width; `margin` is extra room on both sides for the block frames."""
    left, right = _reach(seq, widths)
    if widths:
        left[0] += margin
        right[-1] += margin
    index = {p: i for i, p in enumerate(seq.participants)}
    lpad, rpad = _side_pads(seq)
    gaps = [_gap(rpad.get(i, 0), lpad.get(i + 1, 0)) for i in range(len(widths) - 1)]
    need = {(i, i + 1): right[i] + gaps[i] + left[i + 1] + 1 for i in range(len(widths) - 1)}
    for step in seq.steps:
        if step.kind != "note" and step.source != step.target:
            i, j = sorted((index[step.source], index[step.target]))
            need[(i, j)] = max(need.get((i, j), 0), str_width(step.text) + 2 * MESSAGE_PAD + 1)
    centers: list[int] = []
    for j in range(len(widths)):
        reach = [centers[i] + need[(i, j)] for i in range(j) if (i, j) in need]
        centers.append(max(reach, default=left[0]))
    width = centers[-1] + right[-1] + 1 if centers else 0
    return centers, width


def _gap(right_pad: int, left_pad: int) -> int:
    """Columns between two participants: the frame sides that run there, and a blank column between a side
    and the labels of the participant it does not frame (two sides facing each other may touch)."""
    blank = 0 if right_pad and left_pad else 1
    return max(PARTICIPANT_GAP, right_pad + left_pad + blank)


def _side_pads(seq: Sequence) -> tuple[dict[int, int], dict[int, int]]:
    """How far block frames stand out of the participants they start and end on: ({first participant: columns
    left of it}, {last participant: columns right of it}). The same walk as `_frames`, before any column is known."""
    index = {p: i for i, p in enumerate(seq.participants)}
    closing = (SequenceStep("end"),) * len(open_blocks(seq.steps))
    stack: list[tuple[set[int], list[int]]] = []  # (participants, [deepest pad inside]) of the open blocks
    lpad: dict[int, int] = {}
    rpad: dict[int, int] = {}
    for step in (*seq.steps, *closing):
        if step.kind in BLOCK_KINDS:
            stack.append((set(), [0]))
        elif step.kind == "end":
            cols, inner = stack.pop()
            pad, lo, hi = inner[0] + 1, min(cols, default=0), max(cols, default=0)
            lpad[lo], rpad[hi] = max(lpad.get(lo, 0), pad), max(rpad.get(hi, 0), pad)
            if stack:
                stack[-1][0].update(cols)
                stack[-1][1][0] = max(stack[-1][1][0], pad)
        elif stack:
            stack[-1][0].update(index[n] for n in step.names)
    return lpad, rpad


def _depth(steps: tuple[SequenceStep, ...]) -> int:
    """Deepest block nesting."""
    deepest = level = 0
    for step in steps:
        level += 1 if step.kind in BLOCK_KINDS else -1 if step.kind == "end" else 0
        deepest = max(deepest, level)
    return deepest


def _step_rows(step: SequenceStep) -> int:
    if step.kind in MARKER_KINDS:
        return MARKER_ROWS
    if step.kind == "note":
        return NOTE_ROWS
    return SELF_ROWS if step.source == step.target else MESSAGE_ROWS


def _frames(seq: Sequence, rows: list[int], centers: list[int], widths: list[int]) -> list[SequenceFrame]:
    """Block boxes: each spans the participants its steps touch, one column wider per block nested inside."""
    left, right = _reach(seq, widths)
    index = {p: i for i, p in enumerate(seq.participants)}
    tail = rows[-1] + _step_rows(seq.steps[-1]) if rows else HEAD_ROWS
    closing = [(SequenceStep("end"), tail + k * MARKER_ROWS) for k in range(len(open_blocks(seq.steps)))]
    stack: list[dict] = []  # the open blocks, innermost last
    frames = []
    for step, y in [*zip(seq.steps, rows, strict=True), *closing]:
        if step.kind in BLOCK_KINDS:
            stack.append({"head": step, "top": y, "cols": set(), "dividers": [], "inner": 0, "span": ()})
        elif step.kind == "else":
            stack[-1]["dividers"].append((y, step.text))
        elif step.kind == "end":
            b = stack.pop()
            lo, hi, pad = min(b["cols"], default=0), max(b["cols"], default=0), b["inner"] + 1
            x0 = min([centers[lo] - left[lo] - pad, *b["span"][:1]])
            captions = [_caption(b["head"].kind, b["head"].text), *(_caption("else", t) for _, t in b["dividers"])]
            x1 = max([centers[hi] + right[hi] + pad, x0 + max(map(str_width, captions)) + 3, *b["span"][1:]])
            frames.append(SequenceFrame(b["head"].kind, b["head"].text, b["top"], y, x0, x1, tuple(b["dividers"])))
            if stack:
                stack[-1]["cols"] |= b["cols"]
                stack[-1]["inner"] = max(stack[-1]["inner"], pad)
                outer = stack[-1]["span"] or (x0 - 1, x1 + 1)
                stack[-1]["span"] = (min(outer[0], x0 - 1), max(outer[1], x1 + 1))  # wraps the inner box
        elif stack:
            stack[-1]["cols"].update(index[n] for n in step.names)
    return frames


@lru_cache(maxsize=SEQUENCE_CACHE)
def sequence_layout(seq: Sequence) -> SequenceLayout:
    """Geometry of the sequence (cached: the sequence is immutable)."""
    widths = [str_width(p) + 2 * (PARTICIPANT_PAD + 1) for p in seq.participants]
    centers, width = _centers(seq, widths, _depth(seq.steps))
    rows, y = [], HEAD_ROWS
    for step in seq.steps:
        rows.append(y)
        y += _step_rows(step)
    y += MARKER_ROWS * len(open_blocks(seq.steps))  # blocks left open close at the bottom
    if not seq.participants:
        return SequenceLayout((), tuple(widths), tuple(rows), width, 0)
    frames = tuple(_frames(seq, rows, centers, widths))
    width = max([width, *(f.right + 1 for f in frames)])
    return SequenceLayout(tuple(centers), tuple(widths), tuple(rows), width, y + TAIL_ROWS, frames)


def _frame(buf: Buffer, area: Rect, corners: tuple[str, ...], cell: tuple, clip: Rect) -> None:
    """Plain box border (the six characters of `BORDERS`)."""
    tl, tr, bl, br, hz, vt = corners
    x, y, w, h = area
    buf.put(x, y, tl + hz * (w - 2) + tr, cell, clip)
    buf.put(x, y + h - 1, bl + hz * (w - 2) + br, cell, clip)
    for yy in range(y + 1, y + h - 1):
        buf.put(x, yy, vt, cell, clip)
        buf.put(x + w - 1, yy, vt, cell, clip)


class SequenceView(Pickable):
    """Drawing of a `Sequence`: participants, lifelines, messages, notes and activation bars.

        SequenceView(Sequence().message("Client", "API", "GET").reply("API", "Client", "200 OK"), on_select=show)

    `selected` (a participant) is highlighted with `$primary`. With `on_select` a click on a participant, or
    ←/→ and enter while it has the focus, calls `on_select(model, name)`. With `id`, each participant is a
    click target `(id, name)`.
    """

    __slots__ = ("sequence",)

    def __init__(self, sequence: Sequence, *, selected: str | None = None, on_select: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, id: Hashable | None = None, **layout) -> None:
        if not isinstance(sequence, Sequence):
            raise TypeError(f"SequenceView: expected a Sequence, got {type(sequence).__name__}")
        super().__init__(tuple(sequence.participants), selected=selected, on_select=on_select, value=value,
                         key=key, id=id, **layout)
        self.sequence = sequence

    def _measure(self, max_w: int) -> tuple[int, int]:
        lay = sequence_layout(self.sequence)
        return min(lay.width, max_w), lay.height

    def _render(self, buf: Buffer, rect: Rect) -> None:
        seq, lay = self.sequence, sequence_layout(self.sequence)
        index = {p: i for i, p in enumerate(seq.participants)}
        active = {(index[p], y) for p, a, b in activations(seq) for y in range(lay.rows[a] + 1, lay.rows[b] + 2)}
        for i, c in enumerate(lay.centers):
            for y in range(HEAD_ROWS, lay.height):
                on = (i, y) in active
                buf.put(rect.x + c, rect.y + y, "┃" if on else "│", (ACTIVE_STYLE if on else LIFELINE_STYLE).cell,
                        rect)
        for frame in lay.frames:
            self._frame(buf, rect, frame, lay.centers, active)
        for step, y in zip(seq.steps, lay.rows, strict=True):
            if step.kind not in MARKER_KINDS:
                self._step(buf, rect, lay, y, step, active, index)
        self._heads(buf, rect, lay)

    def _step(self, buf: Buffer, rect: Rect, lay: Any, y: int, step: Any, active: set, index: dict) -> None:
        """One step on its row: a note, a message from a participant to itself, or one between two."""
        if step.kind == "note":
            self._note(buf, rect, lay.centers[index[step.source]], y, step.text)
        elif step.source == step.target:
            self._self_message(buf, rect, lay.centers[index[step.source]], y, step, active, index)
        else:
            self._message(buf, rect, lay, y, step, active, index)

    def _message(self, buf: Buffer, clip: Rect, lay: SequenceLayout, y: int, step: SequenceStep,
                 active: set, index: dict[str, int]) -> None:
        i, j = index[step.source], index[step.target]
        a, b = lay.centers[i], lay.centers[j]
        size = str_width(step.text)
        label_x = min(a, b) + 1 + (abs(b - a) - 1 - size) // 2
        buf.put(clip.x + label_x, clip.y + y, step.text, LABEL_STYLE.cell, clip)
        d = 1 if b > a else -1
        lifelines = set(lay.centers)
        line = "┄" if step.kind == "reply" else "─"
        row = clip.y + y + 1
        for x in range(a + d, b - d, d):
            buf.put(clip.x + x, row, "┼" if x in lifelines else line, EDGE_STYLE.cell, clip)
        on = (i, y + 1) in active
        start = ("┠" if on else "├") if d > 0 else ("┨" if on else "┤")
        buf.put(clip.x + a, row, start, (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)
        buf.put(clip.x + b - d, row, ARROWS[E] if d > 0 else ARROWS[W], EDGE_STYLE.cell, clip)

    def _self_message(self, buf: Buffer, clip: Rect, c: int, y: int, step: SequenceStep, active: set,
                      index: dict[str, int]) -> None:
        dashed = step.kind == "reply"
        x, top = clip.x + c, clip.y + y + 1
        on = (index[step.source], y + 1) in active
        buf.put(x, top, "┠" if on else "├", (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)
        buf.put(x + 1, top, ("┄" if dashed else "─") + "┐", EDGE_STYLE.cell, clip)
        buf.put(x + SELF_LOOP_WIDTH + 1, top, step.text, LABEL_STYLE.cell, clip)
        buf.put(x + 2, top + 1, "┆" if dashed else "│", EDGE_STYLE.cell, clip)
        buf.put(x + 1, top + 2, ARROWS[W] + "┘", EDGE_STYLE.cell, clip)

    def _frame(self, buf: Buffer, clip: Rect, frame: SequenceFrame, centers: tuple[int, ...], active: set) -> None:
        """Block box: sides, the top with kind and label, dashed "else" dividers and the bottom.
        Lifelines cross the horizontal lines as ┼ (╂ while active)."""
        x0, w, cell = clip.x + frame.left, frame.right - frame.left + 1, BORDER_STYLE.cell
        for y in range(frame.top + 1, frame.bottom):
            buf.put(x0, clip.y + y, "│", cell, clip)
            buf.put(x0 + w - 1, clip.y + y, "│", cell, clip)
        dividers = ((y, "├┄┤", "else", label) for y, label in frame.dividers)
        lines = [(frame.top, "┌─┐", frame.kind, frame.label), *dividers, (frame.bottom, "└─┘", "", "")]
        for y, ends, kind, label in lines:  # ends: left corner, line, right corner
            buf.put(x0, clip.y + y, ends[0] + ends[1] * (w - 2) + ends[2], cell, clip)
            for i in (i for i, c in enumerate(centers) if frame.left < c < frame.right):
                on = (i, y) in active
                buf.put(clip.x + centers[i], clip.y + y, "╂" if on else "┼", ACTIVE_STYLE.cell if on else cell, clip)
            if kind:
                x = buf.put(x0 + 2, clip.y + y, f" {kind} ", BLOCK_STYLE.cell, clip)
                buf.put(x, clip.y + y, f"{label} " if label else "", LABEL_STYLE.cell, clip)

    def _note(self, buf: Buffer, clip: Rect, c: int, y: int, text: str) -> None:
        w = str_width(text) + 2 * (NOTE_PAD + 1)
        area = Rect(clip.x + c - w // 2, clip.y + y + 1, w, NOTE_ROWS - 1)
        buf.fill(area, " ", NOTE_STYLE.cell)
        _frame(buf, area, BORDERS["square"], (NOTE_STYLE | LIFELINE_STYLE).cell, clip)
        buf.put(area.x + NOTE_PAD + 1, area.y + 1, text, NOTE_STYLE.cell, clip)

    def _heads(self, buf: Buffer, clip: Rect, lay: SequenceLayout) -> None:
        for name, c, w in zip(self.sequence.participants, lay.centers, lay.widths, strict=True):
            look = self._look(name)
            name_cell, border = (Style(bold=True) | look).cell, (BORDER_STYLE | look).cell
            area = Rect(clip.x + c - w // 2, clip.y, w, HEAD_ROWS)
            buf.fill(area.inset(1, 1, 1, 1), " ", Style().cell)
            _frame(buf, area, BORDERS["rounded"], border, clip)
            buf.put(area.x + PARTICIPANT_PAD + 1, area.y + 1, name, name_cell, clip)
            if lay.height > HEAD_ROWS:
                buf.put(clip.x + c, area.y + HEAD_ROWS - 1, "┬", border, clip)
            self._target(buf, name, area)
