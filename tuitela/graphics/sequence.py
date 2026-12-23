"""Sequence diagrams: participants, messages, replies, notes and framed blocks (loop, alt, opt)."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Hashable
from dataclasses import dataclass, replace
from functools import cached_property
from itertools import accumulate
from operator import add, itemgetter
from typing import Any

from ..core.keys import PICK_KEYS, Click
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import UNSET
from ..render.style import BORDERS, Style, StyleLike, as_style, default_border
from ..render.text import str_width
from .graphview import ARROWS, BORDER_STYLE, EDGE_STYLE, LABEL_STYLE, SELECTED_STYLE, E, NodePick, Pickable, W

# ---------------------------------------------------------------- sequence diagram

BLOCK_KINDS = ("loop", "alt", "opt")  # framed groups of steps; "else" splits an "alt", "end" closes the block
MARKER_KINDS = (*BLOCK_KINDS, "else", "end")
STEP_KINDS = ("message", "reply", "note", "stream", *MARKER_KINDS)
PARTICIPANT_PAD = 1  # space inside the participant box
PARTICIPANT_GAP = 2  # minimum space between neighbouring boxes (wider where block frames run between them)
MESSAGE_PAD = 2  # space between the message text and the lifelines
NOTE_PAD = 1  # space inside the note
SELF_LOOP_WIDTH = 3  # "├─┐" of a message to itself
HEAD_ROWS = 3  # participant boxes (one more when some participant has a detail)
MESSAGE_ROWS = 2  # text and arrow
SELF_ROWS = 4  # spacing and the three-row loop
NOTE_ROWS = 4  # spacing and the three-row box
TAIL_ROWS = 1  # lifeline after the last step
MARKER_ROWS = 1  # frame top, "else" divider or frame bottom
SELF_TEXT_ROW, NOTE_TEXT_ROW = 1, 2  # where the text is in the rows of a message to itself and of a note
ASIDE_PAD = 1  # column at the left of the asides: the band of the marked step does not touch them
ASIDE_GAP = 2  # columns between the asides and the ladder
LINES = {"message": ("─", "┼"), "reply": ("┄", "┼"), "stream": ("═", "╪")}  # the line, and where it crosses a lifeline
STEP_KEYS = {"up": -1, "down": 1}
STEP_HINTS = (("↑/↓", "step"), ("enter", "select"))
BOTH_HINTS = (("↑/↓", "step"), ("←/→", "participant"), ("enter", "select"))

LIFELINE_STYLE = Style(fg="$border")
ACTIVE_STYLE = Style(fg="$primary")
NOTE_STYLE = Style(fg="$fg", bg="$surface")
BLOCK_STYLE = Style(fg="$secondary", bold=True)
ASIDE_STYLE = Style(fg="$muted")
STEP_MARK = Style(bg="$surface")  # behind the marked step


@dataclass(frozen=True)
class SequenceStep:
    """A sequence step: message ("message"), reply ("reply"), note ("note", `source` only), two-way stream
    ("stream") or a block marker without participants: "loop", "alt" or "opt" open a block, "else" splits an
    "alt", "end" closes.

        SequenceStep("message", "Client", "API", "GET /users", aside="+0.213", style="$success")
        SequenceStep("loop", text="every minute")

    `aside` is a short text at the left of the ladder (a time, an interval); `style` covers the step's text and
    arrow. A block marker takes neither.
    """

    kind: str
    source: str = ""
    target: str = ""
    text: str = ""
    aside: str = ""
    style: StyleLike = None

    def __post_init__(self) -> None:
        if self.kind not in STEP_KINDS:
            raise ValueError(f"unknown step: {self.kind!r} (options: {', '.join(STEP_KINDS)})")
        if any(not isinstance(text, str) or "\n" in text for text in (self.text, self.aside)):
            raise ValueError("a step's text and aside are a single line each")
        as_style(self.style)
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
    such as a time, and `style=`, for the step's text and arrow.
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

    def message(self, source: str, target: str, text: str = "", *, aside: str = "",
                style: StyleLike = None) -> Sequence:
        return self._add(SequenceStep("message", source, target, text, aside, style))

    def reply(self, source: str, target: str, text: str = "", *, aside: str = "", style: StyleLike = None) -> Sequence:
        return self._add(SequenceStep("reply", source, target, text, aside, style))

    def note(self, participant: str, text: str, *, aside: str = "", style: StyleLike = None) -> Sequence:
        return self._add(SequenceStep("note", participant, "", text, aside, style))

    def stream(self, source: str, target: str, text: str = "", *, aside: str = "",
               style: StyleLike = None) -> Sequence:
        """A two-way line between two participants (`◀═══▶`): media, a socket that stays open."""
        return self._add(SequenceStep("stream", source, target, text, aside, style))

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
    def _layouts(self) -> dict[int, SequenceLayout]:
        """The layout for each `gap` it was drawn with."""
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


@dataclass(frozen=True)
class SequenceLayout:
    """Geometry of a sequence: center and width of each participant and row of each step. `aside`: columns of the
    texts at the left (0: none). `head`: rows of the participant boxes. `active`: the rows (first, one past
    the last) of each participant's activation bars, in order and apart."""

    centers: tuple[int, ...]
    widths: tuple[int, ...]
    rows: tuple[int, ...]
    width: int
    height: int
    frames: tuple[SequenceFrame, ...] = ()
    aside: int = 0
    head: int = HEAD_ROWS
    active: tuple[tuple[tuple[int, int], ...], ...] = ()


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


def _widest(steps: tuple[SequenceStep, ...]) -> dict[tuple[str, str, str], int]:
    """The widest text of each (kind, source, target): all the columns depend on, whatever the number of steps."""
    widest: dict[tuple[str, str, str], int] = {}
    for step in steps:
        key, size = (step.kind, step.source, step.target), str_width(step.text)
        if size >= widest.get(key, 0):
            widest[key] = size
    return widest


def _reach(index: dict[str, int], widest: dict, widths: list[int]) -> tuple[list[int], list[int]]:
    """How much each participant takes left and right of its lifeline (box, notes, loops)."""
    left = [w // 2 for w in widths]
    right = [w - w // 2 - 1 for w in widths]
    for (kind, source, target), size in widest.items():
        if kind in MARKER_KINDS:
            continue
        i = index[source]
        if kind == "note":
            note = size + 2 * (NOTE_PAD + 1)
            left[i], right[i] = max(left[i], note // 2), max(right[i], note - note // 2 - 1)
        elif source == target:
            right[i] = max(right[i], SELF_LOOP_WIDTH + 1 + size)
    return left, right


def _centers(index: dict[str, int], widest: dict, reach: tuple[list[int], list[int]], margins: tuple[int, int],
             pads: tuple[dict[int, int], dict[int, int]]) -> tuple[list[int], int]:
    """Lifeline columns and total width. `margins`: extra room left and right (the block frames, the asides)."""
    (left, right), (lpad, rpad), count = reach, pads, len(index)
    gaps = [_gap(rpad.get(i, 0), lpad.get(i + 1, 0)) for i in range(count - 1)]
    need = {(i, i + 1): right[i] + gaps[i] + left[i + 1] + 1 for i in range(count - 1)}
    for (kind, source, target), size in widest.items():
        if kind in LINES and source != target:
            i, j = sorted((index[source], index[target]))
            need[(i, j)] = max(need.get((i, j), 0), size + 2 * MESSAGE_PAD + 1)
    centers: list[int] = []
    for j in range(count):
        before = [centers[i] + need[(i, j)] for i in range(j) if (i, j) in need]
        centers.append(max(before, default=margins[0] + left[0]))
    width = centers[-1] + right[-1] + margins[1] + 1 if centers else 0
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


def _lead(step: SequenceStep, gap: int) -> int:
    """Blank rows that `gap` adds above the step: a note and a message to itself already start with one."""
    return 0 if step.kind in MARKER_KINDS else max(0, gap - (1 if _text_row(step) else 0))


def _text_row(step: SequenceStep) -> int:
    """The row, among the step's own, that holds its text."""
    if step.kind == "note":
        return NOTE_TEXT_ROW
    return SELF_TEXT_ROW if step.source == step.target else 0


def _frames(seq: Sequence, rows: tuple[int, ...], tail: int, centers: list[int],
            reach: tuple[list[int], list[int]]) -> list[SequenceFrame]:
    """Block boxes: each spans the participants its steps touch, one column wider per block nested inside. `tail`:
    the row after the last step."""
    left, right = reach
    index = {p: i for i, p in enumerate(seq.participants)}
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


def _active_rows(seq: Sequence, rows: tuple[int, ...]) -> tuple[tuple[tuple[int, int], ...], ...]:
    """`SequenceLayout.active`: the activation bars of each participant, the ones that overlap joined."""
    spans: dict[str, list[tuple[int, int]]] = {p: [] for p in seq.participants}
    for who, call, reply in sorted(activations(seq), key=itemgetter(1)):
        top, stop, mine = rows[call] + 1, rows[reply] + 2, spans[who]
        if mine and top <= mine[-1][1]:
            mine[-1] = (mine[-1][0], max(stop, mine[-1][1]))
        else:
            mine.append((top, stop))
    return tuple(map(tuple, spans.values()))


def sequence_layout(seq: Sequence, gap: int = 0) -> SequenceLayout:
    """Geometry of the sequence with `gap` blank rows above each step (kept with it: the sequence is immutable)."""
    if gap not in seq._layouts:
        seq._layouts[gap] = _lay_out(seq, gap)
    return seq._layouts[gap]


def _lay_out(seq: Sequence, gap: int) -> SequenceLayout:
    """shortcut: a sequence that grew is laid out whole, once (1 to 3 ms per thousand steps); extend the layout
    of the sequence it grew from if ladders of tens of thousands of steps must grow live."""
    details, head = dict(seq.details), HEAD_ROWS + bool(seq.details)
    widths = tuple(max(str_width(p), str_width(details.get(p, ""))) + 2 * (PARTICIPANT_PAD + 1)
                   for p in seq.participants)
    leads = [_lead(step, gap) for step in seq.steps] if gap else [0] * len(seq.steps)
    *tops, tail = accumulate(map(add, map(_step_rows, seq.steps), leads), initial=head)
    rows = tuple(map(add, tops, leads))
    if not seq.participants:
        return SequenceLayout((), widths, rows, 0, 0)
    index = {p: i for i, p in enumerate(seq.participants)}
    widest = _widest(seq.steps)
    framed = any(kind in BLOCK_KINDS for kind, _, _ in widest)  # no block: nothing to walk the steps for
    margin = _depth(seq.steps) if framed else 0
    aside = max((ASIDE_PAD + str_width(step.aside) for step in seq.steps if step.aside), default=0)
    reach = _reach(index, widest, list(widths))
    margins = (margin + (aside + ASIDE_GAP if aside else 0), margin)
    centers, width = _centers(index, widest, reach, margins, _side_pads(seq) if framed else ({}, {}))
    frames = tuple(_frames(seq, rows, tail, centers, reach)) if framed else ()
    width = max([width, *(f.right + 1 for f in frames)])
    open_rows = MARKER_ROWS * len(open_blocks(seq.steps)) if framed else 0  # blocks left open close at the bottom
    return SequenceLayout(tuple(centers), widths, rows, width, tail + open_rows + TAIL_ROWS, frames, aside, head,
                          _active_rows(seq, rows))


def _active_in(lay: SequenceLayout, shown: range) -> set[tuple[int, int]]:
    """(participant, row) of the activation bars in the rows `shown`."""
    active: set[tuple[int, int]] = set()
    for i, spans in enumerate(lay.active):
        for k in range(max(0, bisect_left(spans, (shown.start, 0)) - 1), len(spans)):
            top, stop = spans[k]
            if top >= shown.stop:
                break
            active.update((i, y) for y in range(max(top, shown.start), min(stop, shown.stop)))
    return active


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

        SequenceView(Sequence().message("Client", "API", "GET").reply("API", "Client", "200 OK"), on_pick=show)
        SequenceView(m.calls, selected_step=m.step, on_pick_step=open_step)      # open_step(m, index)

    `selected` (a participant) is highlighted with `$primary`. With `on_pick` a click on a participant, or
    ←/→ and enter while it has the focus, calls `on_pick(model, name)`. With `id`, each participant is a
    click target `(id, name)`.

    `selected_step` is the index in `Sequence.steps` of the highlighted step, kept in your model. With
    `on_pick_step`, ↑/↓ call `on_pick_step(model, index)` with the step before or after it, a click with the step
    under the pointer and enter with the marked one again; block markers are skipped. Around it, a `Viewport` that
    scrolls by itself keeps the marked step in view, and with `anchor="bottom"` follows a ladder that grows.

    `sticky=True` keeps the participants at the top of that `Viewport` while the steps scroll. `gap` is the number of
    blank rows above each step; the highlight of the marked one covers them.
    """

    __slots__ = ("gap", "selected_step", "sequence", "sticky")

    def __init__(self, sequence: Sequence, *, selected: str | None = None, on_pick: Callable | None = None,
                 selected_step: int | None = None, on_pick_step: Callable | None = None, gap: int = 0,
                 sticky: bool = False, value: Any = UNSET, key: Hashable | None = None,
                 id: Hashable | None = None, **layout) -> None:
        if not isinstance(sequence, Sequence):
            raise TypeError(f"SequenceView: expected a Sequence, got {type(sequence).__name__}")
        if not isinstance(gap, int) or gap < 0:
            raise ValueError(f"SequenceView: gap must be 0 or more rows, got {gap!r}")
        super().__init__(tuple(sequence.participants), selected=selected, on_pick=on_pick, value=value,
                         key=key, id=id, **layout)
        if on_pick_step is not None:
            self.on["pick_step"] = on_pick_step
        self.sequence = sequence
        self.selected_step = selected_step
        self.gap = gap
        self.sticky = sticky

    # ------------------------------------------------------------ picking

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        if "pick_step" not in self.on:
            return super().hints
        return BOTH_HINTS if "pick" in self.on else STEP_HINTS

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._mine(msg.target) and ("pick" if msg.target[1] in self.state.ids else "pick_step") in self.on
        name = getattr(msg, "name", None)
        if "pick_step" in self.on and (name in STEP_KEYS or name in PICK_KEYS):
            return True
        return "pick" in self.on and super().handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state, name = self.state, getattr(msg, "name", None)
        if isinstance(msg, Click) and msg.target[1] not in state.ids:
            return self._picked(msg.target[1])
        if "pick_step" in self.on and name in STEP_KEYS:
            return self._picked(self._step_from(STEP_KEYS[name]))
        if "pick_step" in self.on and name in PICK_KEYS and (state.steps or "pick" not in self.on):
            return self._picked(self._marked())
        state, events = super().react(msg)
        return state.set(steps=False), events

    def _picked(self, step: int | None) -> tuple[NodePick, tuple[tuple[str, Any], ...]]:
        return self.state.set(steps=True), (() if step is None else (("pick_step", step),))

    def _step_from(self, delta: int) -> int | None:
        """The step before (-1) or after (1) the marked one; with none marked, the last or the first."""
        steps, at = self.sequence.steps, self.selected_step
        if at is None or not 0 <= at < len(steps):
            at = -1 if delta > 0 else len(steps)
        others = range(at + delta, len(steps) if delta > 0 else -1, delta)
        return next((i for i in others if steps[i].kind not in MARKER_KINDS), None)

    def _marked(self) -> int | None:
        """`selected_step` when it is a step that can be marked."""
        at, steps = self.selected_step, self.sequence.steps
        return at if at is not None and 0 <= at < len(steps) and steps[at].kind not in MARKER_KINDS else None

    def _step_area(self, rect: Rect, lay: SequenceLayout, i: int) -> Rect:
        """The rows of step `i` and the gap above it, across the ladder drawn in `rect`."""
        step = self.sequence.steps[i]
        lead = _lead(step, self.gap)
        return Rect(rect.x, rect.y + lay.rows[i] - lead, min(rect.w, lay.width), lead + _step_rows(step))

    def spot(self, rect: Rect) -> Rect | None:
        marked = self._marked()
        if marked is None:
            return None
        lay = self._lay()
        area = self._step_area(rect, lay, marked)
        if area.y - rect.y == lay.head + marked * MARKER_ROWS:  # only markers above: the participants show with it
            return Rect(area.x, rect.y, area.w, area.y + area.h - rect.y)
        above = lay.head if self.sticky else 0  # the rows the participants cover
        return Rect(area.x, area.y - above, area.w, area.h + above)

    # ------------------------------------------------------------ drawing

    def _lay(self) -> SequenceLayout:
        return sequence_layout(self.sequence, self.gap)

    def _measure(self, max_w: int) -> tuple[int, int]:
        lay = self._lay()
        return min(lay.width, max_w), lay.height

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lay = self._lay()
        if not self.sticky or rect.y >= 0:
            self._ladder(buf, rect, lay)
            self._heads(buf, rect, lay)
            return
        rows = buf.h - lay.head  # scrolled: the steps go in a window of their own, under the participants
        if rows > 0:
            window = buf.sub(rect.w, rows)
            self._ladder(window, Rect(0, rect.y - lay.head, rect.w, rect.h), lay)
            buf.blit(window, rect.x, lay.head, 0, rows, rect)
        top = min(0, rect.y + lay.height - lay.head)  # the end of the ladder pushes them out
        self._heads(buf, Rect(rect.x, top, rect.w, lay.head), lay)

    def _ladder(self, buf: Buffer, rect: Rect, lay: SequenceLayout) -> None:
        """Everything under the participants."""
        shown = range(max(0, -rect.y), min(lay.height, rect.h, buf.h - rect.y))  # inside a Viewport, its window
        active, marked = _active_in(lay, shown), self._marked()
        if marked is not None:
            buf.fill(self._step_area(rect, lay, marked), " ", STEP_MARK.cell, rect)
        for i, c in enumerate(lay.centers):
            for y in range(max(lay.head, shown.start), shown.stop):
                on = (i, y) in active
                buf.put(rect.x + c, rect.y + y, "┃" if on else "│", (ACTIVE_STYLE if on else LIFELINE_STYLE).cell,
                        rect)
        for frame in lay.frames:
            if frame.top < shown.stop and frame.bottom >= shown.start:
                self._frame(buf, rect, frame, lay.centers, active, shown)
        self._steps(buf, rect, lay, shown, active)

    def _steps(self, buf: Buffer, rect: Rect, lay: SequenceLayout, shown: range, active: set) -> None:
        """The steps in the rows `shown`, their asides and their click targets."""
        index = {p: i for i, p in enumerate(self.sequence.participants)}
        marked, pickable = self._marked(), self.pinned is None and "pick_step" in self.on
        for i in range(max(0, bisect_right(lay.rows, shown.start) - 1), bisect_left(lay.rows, shown.stop)):
            step = self.sequence.steps[i]
            if step.kind in MARKER_KINDS:
                continue
            look = SELECTED_STYLE | step.style if i == marked else as_style(step.style)
            self._step(buf, rect, lay, lay.rows[i], step, look, active, index)
            if step.aside:
                y = rect.y + lay.rows[i] + _text_row(step)
                buf.put(rect.x + lay.aside - str_width(step.aside), y, step.aside, ASIDE_STYLE.cell, rect)
            if pickable:
                buf.regions.append(((self._tag(), i), self._step_area(rect, lay, i).intersect(rect)))

    def _step(self, buf: Buffer, rect: Rect, lay: SequenceLayout, y: int, step: SequenceStep, look: Style,
              active: set, index: dict[str, int]) -> None:
        """One step on its row: a note, a message from a participant to itself, or a line between two."""
        if step.kind == "note":
            self._note(buf, rect, lay.centers[index[step.source]], y, step.text, look)
        elif step.source == step.target:
            self._self_message(buf, rect, lay.centers[index[step.source]], y, step, look, active, index)
        else:
            self._message(buf, rect, lay, y, step, look, active, index)

    def _message(self, buf: Buffer, clip: Rect, lay: SequenceLayout, y: int, step: SequenceStep, look: Style,
                 active: set, index: dict[str, int]) -> None:
        i, j = index[step.source], index[step.target]
        a, b = lay.centers[i], lay.centers[j]
        size = str_width(step.text)
        label_x = min(a, b) + 1 + (abs(b - a) - 1 - size) // 2
        buf.put(clip.x + label_x, clip.y + y, step.text, (LABEL_STYLE | look).cell, clip)
        d = 1 if b > a else -1
        lifelines = set(lay.centers)
        line, crossing = LINES[step.kind]
        row, cell = clip.y + y + 1, (EDGE_STYLE | look).cell
        for x in range(a + d, b - d, d):
            buf.put(clip.x + x, row, crossing if x in lifelines else line, cell, clip)
        buf.put(clip.x + b - d, row, ARROWS[E] if d > 0 else ARROWS[W], cell, clip)
        if step.kind == "stream":  # an arrow at both ends: it leaves from neither
            buf.put(clip.x + a + d, row, ARROWS[W] if d > 0 else ARROWS[E], cell, clip)
            return
        on = (i, y + 1) in active
        start = ("┠" if on else "├") if d > 0 else ("┨" if on else "┤")
        buf.put(clip.x + a, row, start, (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)

    def _self_message(self, buf: Buffer, clip: Rect, c: int, y: int, step: SequenceStep, look: Style, active: set,
                      index: dict[str, int]) -> None:
        dashed, cell = step.kind == "reply", (EDGE_STYLE | look).cell
        x, top = clip.x + c, clip.y + y + SELF_TEXT_ROW
        on = (index[step.source], y + SELF_TEXT_ROW) in active
        buf.put(x, top, "┠" if on else "├", (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)
        buf.put(x + 1, top, ("┄" if dashed else "─") + "┐", cell, clip)
        buf.put(x + SELF_LOOP_WIDTH + 1, top, step.text, (LABEL_STYLE | look).cell, clip)
        buf.put(x + 2, top + 1, "┆" if dashed else "│", cell, clip)
        buf.put(x + 1, top + 2, ARROWS[W] + "┘", cell, clip)

    def _frame(self, buf: Buffer, clip: Rect, frame: SequenceFrame, centers: tuple[int, ...], active: set,
               shown: range) -> None:
        """Block box: sides, the top with kind and label, dashed "else" dividers and the bottom.
        Lifelines cross the horizontal lines as ┼ (╂ while active)."""
        x0, w, cell = clip.x + frame.left, frame.right - frame.left + 1, BORDER_STYLE.cell
        for y in range(max(frame.top + 1, shown.start), min(frame.bottom, shown.stop)):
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

    def _note(self, buf: Buffer, clip: Rect, c: int, y: int, text: str, look: Style) -> None:
        w = str_width(text) + 2 * (NOTE_PAD + 1)
        area = Rect(clip.x + c - w // 2, clip.y + y + 1, w, NOTE_ROWS - 1)
        buf.fill(area, " ", NOTE_STYLE.cell, clip)
        _frame(buf, area, BORDERS["square"], (NOTE_STYLE | LIFELINE_STYLE | look).cell, clip)
        buf.put(area.x + NOTE_PAD + 1, area.y + 1, text, (NOTE_STYLE | look).cell, clip)

    def _heads(self, buf: Buffer, clip: Rect, lay: SequenceLayout) -> None:
        details = dict(self.sequence.details)
        for name, c, w in zip(self.sequence.participants, lay.centers, lay.widths, strict=True):
            look = self._look(name)
            name_cell, border = (Style(bold=True) | look).cell, (BORDER_STYLE | look).cell
            area = Rect(clip.x + c - w // 2, clip.y, w, lay.head)
            buf.fill(area.inset(1, 1, 1, 1), " ", Style().cell, clip)
            _frame(buf, area, BORDERS[default_border()], border, clip)
            buf.put(area.x + (w - str_width(name)) // 2, area.y + 1, name, name_cell, clip)
            if detail := details.get(name):
                buf.put(area.x + (w - str_width(detail)) // 2, area.y + 2, detail, ASIDE_STYLE.cell, clip)
            if lay.height > lay.head:
                buf.put(clip.x + c, area.y + lay.head - 1, "┬", border, clip)
            self._target(buf, name, area)
