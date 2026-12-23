"""Where each part of a sequence diagram goes: columns of the participants, rows of the steps, block frames."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, replace
from itertools import accumulate, pairwise
from operator import add, itemgetter

from ...render.text import str_width
from .model import BLOCK_KINDS, MARKER_KINDS, Sequence, SequenceStep, activations, open_blocks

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
COMPACT_ROWS = 1  # any step of a compact ladder
MARKER_ROWS = 1  # frame top, "else" divider or frame bottom
SELF_TEXT_ROW, NOTE_TEXT_ROW = 1, 2  # where the text is in the rows of a message to itself and of a note
COMPACT_PAD = 3  # compact: at each side of the text, a space and two columns of arrow
ASIDE_PAD = 1  # column at the left of the asides: the band of the marked step does not touch them
ASIDE_GAP = 2  # columns between the asides and the ladder
LINES = {"message": ("─", "┼"), "reply": ("┄", "┼"), "stream": ("═", "╪")}  # the line, and where it crosses a lifeline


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
        key, size = (step.kind, step.source, step.target), max(str_width(step.text), str_width(step.detail))
        if size >= widest.get(key, 0):
            widest[key] = size
    return widest


def start_column(i: int, count: int, center: int, width: int) -> int:
    """Compact: the first column of a text at the lifeline of participant `i`. The first and the last participant
    grow inwards, so the lifelines reach the sides."""
    if i == 0:
        return center
    return center - width + 1 if i == count - 1 else center - width // 2


def _compact_reach(index: dict[str, int], widest: dict, widths: tuple[int, ...]) -> tuple[list[int], list[int]]:
    """`_reach` of a compact ladder, with a blank column between the outer lifelines and a block frame."""
    count, edge = len(index), int(any(kind in BLOCK_KINDS for kind, _, _ in widest))
    taken = [(i, w, False) for i, w in enumerate(widths)]
    for (kind, source, target), size in widest.items():
        if kind == "note":
            taken.append((index[source], size + 2 * NOTE_PAD, False))
        elif kind in LINES and source == target:
            taken.append((index[source], SELF_LOOP_WIDTH + 1 + size, True))
    left, right = [edge] * count, [edge] * count
    for i, w, loop in taken:
        start = 0 if loop and i < count - 1 else start_column(i, count, 0, w)  # a loop leaves to one side
        left[i], right[i] = max(left[i], -start), max(right[i], start + w - 1)
    return left, right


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
             pads: tuple[dict[int, int], dict[int, int]], text_pad: int) -> tuple[list[int], int]:
    """Lifeline columns and total width. `margins`: extra room left and right (the block frames, the asides);
    `text_pad`: columns between the text of a message and the lifelines."""
    (left, right), (lpad, rpad), count = reach, pads, len(index)
    gaps = [_gap(rpad.get(i, 0), lpad.get(i + 1, 0)) for i in range(count - 1)]
    need = {(i, i + 1): right[i] + gaps[i] + left[i + 1] + 1 for i in range(count - 1)}
    for (kind, source, target), size in widest.items():
        if kind in LINES and source != target:
            i, j = sorted((index[source], index[target]))
            need[(i, j)] = max(need.get((i, j), 0), size + 2 * text_pad + 1)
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


def step_rows(step: SequenceStep, compact: bool = False) -> int:
    if compact:
        return COMPACT_ROWS + bool(step.detail)
    if step.kind in MARKER_KINDS:
        return MARKER_ROWS
    if step.kind == "note":
        return NOTE_ROWS
    return SELF_ROWS if step.source == step.target else MESSAGE_ROWS + bool(step.detail)  # a loop has a row for it


def lead_rows(step: SequenceStep, gap: int, compact: bool = False) -> int:
    """Blank rows that `gap` adds above the step: a note and a message to itself already start with one."""
    return 0 if step.kind in MARKER_KINDS else max(0, gap - (1 if text_row(step, compact) else 0))


def text_row(step: SequenceStep, compact: bool = False) -> int:
    """The row, among the step's own, that holds its text."""
    if compact:
        return 0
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


def _active_rows(seq: Sequence, rows: tuple[int, ...], arrow: int) -> tuple[tuple[tuple[int, int], ...], ...]:
    """`SequenceLayout.active`: the activation bars of each participant, the ones that overlap joined. `arrow`: the
    row of the arrow, among the step's own."""
    spans: dict[str, list[tuple[int, int]]] = {p: [] for p in seq.participants}
    for who, call, reply in sorted(activations(seq), key=itemgetter(1)):
        top, stop, mine = rows[call] + arrow, rows[reply] + arrow + 1, spans[who]
        if mine and top <= mine[-1][1]:
            mine[-1] = (mine[-1][0], max(stop, mine[-1][1]))
        else:
            mine.append((top, stop))
    return tuple(map(tuple, spans.values()))


def sequence_layout(seq: Sequence, gap: int = 0, *, compact: bool = False, width: int | None = None) -> SequenceLayout:
    """Geometry of the sequence with `gap` blank rows above each step (kept with it: the sequence is immutable).
    `compact`: a row per step, across `width` columns (None: what its texts take)."""
    key = gap, compact, width if compact else None
    if key not in seq._layouts:
        if compact and width is not None:
            seq._layouts[key] = _spread(seq, sequence_layout(seq, gap, compact=True), width)
        else:
            seq._layouts[key] = _lay_out(seq, gap, compact)
    return seq._layouts[key]


def _lay_out(seq: Sequence, gap: int, compact: bool) -> SequenceLayout:
    """shortcut: a sequence that grew is laid out whole, once (1 to 3 ms per thousand steps); extend the layout
    of the sequence it grew from if ladders of tens of thousands of steps must grow live."""
    details, box = dict(seq.details), 0 if compact else 2 * (PARTICIPANT_PAD + 1)
    head = (1 if compact else HEAD_ROWS) + bool(details)
    widths = tuple(max(str_width(p), str_width(details.get(p, ""))) + box for p in seq.participants)
    leads = [lead_rows(step, gap, compact) for step in seq.steps] if gap else [0] * len(seq.steps)
    *tops, tail = accumulate(map(add, (step_rows(step, compact) for step in seq.steps), leads), initial=head)
    rows = tuple(map(add, tops, leads))
    if not seq.participants:
        return SequenceLayout((), widths, rows, 0, 0)
    index = {p: i for i, p in enumerate(seq.participants)}
    widest = _widest(seq.steps)
    framed = any(kind in BLOCK_KINDS for kind, _, _ in widest)  # no block: nothing to walk the steps for
    margin = _depth(seq.steps) if framed else 0
    aside = max((ASIDE_PAD + str_width(step.aside) for step in seq.steps if step.aside), default=0)
    reach = _compact_reach(index, widest, widths) if compact else _reach(index, widest, list(widths))
    margins = (margin + (aside + ASIDE_GAP if aside else 0), margin)
    centers, width = _centers(index, widest, reach, margins, _side_pads(seq) if framed else ({}, {}),
                              COMPACT_PAD if compact else MESSAGE_PAD)
    frames = tuple(_frames(seq, rows, tail, centers, reach)) if framed else ()
    width = max([width, *(f.right + 1 for f in frames)])
    open_rows = MARKER_ROWS * len(open_blocks(seq.steps)) if framed else 0  # blocks left open close at the bottom
    return SequenceLayout(tuple(centers), widths, rows, width, tail + open_rows + TAIL_ROWS, frames, aside, head,
                          _active_rows(seq, rows, 0 if compact else 1))


def _spread(seq: Sequence, lay: SequenceLayout, width: int) -> SequenceLayout:
    """The compact layout with its lifelines spread, or squeezed, to `width` columns. The rows stay: with no block,
    the steps are not walked."""
    if len(lay.centers) < 2:
        return lay
    first, last = lay.centers[0], lay.centers[-1]
    rim = 2 + _depth(seq.steps) if lay.frames else 1  # the last lifeline, a blank column and the frames
    span = max(len(lay.centers) - 1, width - rim - first)
    centers = [first + (c - first) * span // (last - first) for c in lay.centers]
    widths = lay.widths
    if span < last - first:  # names that would run over each other are cut
        room = [(b - a) // 2 for a, b in pairwise(centers)]
        middle = (2 * min(pair) - 1 for pair in pairwise(room))
        widths = tuple(max(1, min(w, r)) for w, r in zip(widths, (room[0], *middle, room[-1]), strict=True))
    frames = lay.frames
    if frames:
        index = {p: i for i, p in enumerate(seq.participants)}
        tail = lay.height - TAIL_ROWS - MARKER_ROWS * len(open_blocks(seq.steps))
        frames = tuple(_frames(seq, lay.rows, tail, centers, _compact_reach(index, _widest(seq.steps), widths)))
    return replace(lay, centers=tuple(centers), widths=widths, width=width, frames=frames)


def active_in(lay: SequenceLayout, shown: range) -> set[tuple[int, int]]:
    """(participant, row) of the activation bars in the rows `shown`."""
    active: set[tuple[int, int]] = set()
    for i, spans in enumerate(lay.active):
        for k in range(max(0, bisect_left(spans, (shown.start, 0)) - 1), len(spans)):
            top, stop = spans[k]
            if top >= shown.stop:
                break
            active.update((i, y) for y in range(max(top, shown.start), min(stop, shown.stop)))
    return active
