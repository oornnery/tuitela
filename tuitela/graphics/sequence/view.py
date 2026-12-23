"""`SequenceView`: draws a sequence as a ladder and picks its participants and steps."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Hashable
from itertools import islice, pairwise
from typing import Any

from ...core.keys import PICK_KEYS, Click
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import UNSET
from ...render.style import BORDERS, CellStyle, Style, as_style, default_border
from ...render.text import str_width, truncate
from ..graphview import ARROWS, BORDER_STYLE, EDGE_STYLE, LABEL_STYLE, SELECTED_STYLE, E, NodePick, Pickable, W
from .layout import (
    ASIDE_GAP,
    COMPACT_PAD,
    LINES,
    NOTE_PAD,
    NOTE_ROWS,
    SELF_LOOP_WIDTH,
    SELF_TEXT_ROW,
    SequenceFrame,
    SequenceLayout,
    active_in,
    lead_rows,
    sequence_layout,
    start_column,
    step_rows,
    text_row,
)
from .model import MARKER_KINDS, Sequence, SequenceStep

STEP_KEYS = {"up": -1, "down": 1}
STEP_HINTS = (("↑/↓", "step"), ("enter", "select"))
BOTH_HINTS = (("↑/↓", "step"), ("←/→", "participant"), ("enter", "select"))
LIFELINE_STYLE = Style(fg="$border")
ACTIVE_STYLE = Style(fg="$primary")
NOTE_STYLE = Style(fg="$fg", bg="$surface")
BLOCK_STYLE = Style(fg="$secondary", bold=True)
ASIDE_STYLE = Style(fg="$muted")
STEP_MARK = Style(bg="$surface")  # behind the marked step
ROW_MARK = Style(fg="$bg", bg="$primary", bold=True)  # the marked step of a compact ladder


def _sides(clip: Rect, lay: SequenceLayout, i: int) -> tuple[int, int]:
    """The columns free at the left (up to the asides) and at the right of a lifeline."""
    return lay.centers[i] - (lay.aside + ASIDE_GAP if lay.aside else 0), clip.w - 1 - lay.centers[i]


def _line(kind: str, centers: tuple[int, ...]) -> str:
    """The line between the first and the last of `centers`, over the lifelines in between."""
    line, crossing = LINES[kind]
    return crossing.join(line * (b - a - 1) for a, b in pairwise(centers))


def _frame(buf: Buffer, area: Rect, corners: tuple[str, ...], cell: tuple, clip: Rect) -> None:
    """Plain box border (the six characters of `BORDERS`)."""
    tl, tr, bl, br, hz, vt = corners
    x, y, w, h = area
    buf.put(x, y, tl + hz * (w - 2) + tr, cell, clip)
    buf.put(x, y + h - 1, bl + hz * (w - 2) + br, cell, clip)
    for yy in range(y + 1, y + h - 1):
        buf.put(x, yy, vt, cell, clip)
        buf.put(x + w - 1, yy, vt, cell, clip)


def _row_mark(_cell: CellStyle) -> CellStyle:
    return ROW_MARK.cell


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

    `compact=True` is a row per step, with the text in the arrow, no boxes, and the marked row inverted. The
    participants stay on top, each with its `detail` (an address) in a row below. The ladder spreads across the width
    it is given; where that is less than its texts take, they are cut with an ellipsis.
    """

    __slots__ = ("compact", "gap", "selected_step", "sequence", "sticky")

    def __init__(self, sequence: Sequence, *, selected: str | None = None, on_pick: Callable | None = None,
                 selected_step: int | None = None, on_pick_step: Callable | None = None, gap: int = 0,
                 sticky: bool = False, compact: bool = False, value: Any = UNSET, key: Hashable | None = None,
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
        self.compact = compact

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
        lead = lead_rows(step, self.gap, self.compact)
        rows = lead + step_rows(step, self.compact)
        return Rect(rect.x, rect.y + lay.rows[i] - lead, min(rect.w, lay.width), rows)

    def spot(self, rect: Rect) -> Rect | None:
        marked = self._marked()
        if marked is None:
            return None
        lay = self._lay(rect.w)
        area = self._step_area(rect, lay, marked)
        if all(step.kind in MARKER_KINDS for step in islice(self.sequence.steps, marked)):  # participants show too
            return Rect(area.x, rect.y, area.w, area.y + area.h - rect.y)
        above = lay.head if self.sticky else 0  # the rows the participants cover
        return Rect(area.x, area.y - above, area.w, area.h + above)

    # ------------------------------------------------------------ drawing

    def _lay(self, width: int | None = None) -> SequenceLayout:
        return sequence_layout(self.sequence, self.gap, compact=self.compact, width=width)

    def _measure(self, max_w: int) -> tuple[int, int]:
        lay = self._lay()
        return min(lay.width, max_w), lay.height

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lay = self._lay(rect.w)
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
        active, marked = active_in(lay, shown), self._marked()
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
                y = rect.y + lay.rows[i] + text_row(step, self.compact)
                buf.put(rect.x + lay.aside - str_width(step.aside), y, step.aside, ASIDE_STYLE.cell, rect)
            if self.compact and i == marked:
                buf.recolor(self._step_area(rect, lay, i).intersect(rect), _row_mark)
            if pickable:
                buf.regions.append(((self._tag(), i), self._step_area(rect, lay, i).intersect(rect)))

    def _step(self, buf: Buffer, rect: Rect, lay: SequenceLayout, y: int, step: SequenceStep, look: Style,
              active: set, index: dict[str, int]) -> None:
        """One step on its row: a note, a message from a participant to itself, or a line between two."""
        if self.compact and step.kind == "note":
            self._row_note(buf, rect, lay, y, step, look, index)
        elif self.compact and step.source == step.target:
            self._row_self_message(buf, rect, lay, y, step, look, active, index)
        elif step.kind == "note":
            self._note(buf, rect, lay.centers[index[step.source]], y, step.text, look)
        elif step.source == step.target:
            self._self_message(buf, rect, lay.centers[index[step.source]], y, step, look, active, index)
        else:
            self._message(buf, rect, lay, y, step, look, active, index)

    def _message(self, buf: Buffer, clip: Rect, lay: SequenceLayout, y: int, step: SequenceStep, look: Style,
                 active: set, index: dict[str, int]) -> None:
        """The text and, a row below, its line; compact, the text is over the line."""
        i, j = index[step.source], index[step.target]
        a, b = lay.centers[i], lay.centers[j]
        room, text, arrow = abs(b - a) - 1, step.text, 1
        if self.compact:
            text, arrow = truncate(text, max(0, room - 2 * COMPACT_PAD)), 0
            text = f" {text} " if text else ""
        d, left = 1 if b > a else -1, min(a, b) + 1
        row, cell = clip.y + y + arrow, (EDGE_STYLE | look).cell
        buf.put(clip.x + left, row, _line(step.kind, lay.centers[min(i, j):max(i, j) + 1]), cell, clip)
        label_x = clip.x + left + (room - str_width(text)) // 2
        buf.put(label_x, clip.y + y, text, (LABEL_STYLE | look).cell, clip)
        if step.detail:
            detail = truncate(step.detail, room)
            buf.put(clip.x + left + (room - str_width(detail)) // 2, row + 1, detail, ASIDE_STYLE.cell, clip)
        buf.put(clip.x + b - d, row, ARROWS[E] if d > 0 else ARROWS[W], cell, clip)
        if step.kind == "stream":  # an arrow at both ends: it leaves from neither
            buf.put(clip.x + a + d, row, ARROWS[W] if d > 0 else ARROWS[E], cell, clip)
            return
        on = (i, y + arrow) in active
        start = ("┠" if on else "├") if d > 0 else ("┨" if on else "┤")
        buf.put(clip.x + a, row, start, (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)

    def _row_note(self, buf: Buffer, clip: Rect, lay: SequenceLayout, y: int, step: SequenceStep, look: Style,
                  index: dict[str, int]) -> None:
        """Compact: a note, over the lifeline."""
        i, count = index[step.source], len(lay.centers)
        left, right = _sides(clip, lay, i)
        room = right if i == 0 else left if i == count - 1 else 2 * min(left, right)
        text = f"[{truncate(step.text, max(0, room - 1))}]"
        x = start_column(i, count, clip.x + lay.centers[i], str_width(text))
        buf.put(x, clip.y + y, text, (NOTE_STYLE | look).cell, clip)

    def _row_self_message(self, buf: Buffer, clip: Rect, lay: SequenceLayout, y: int, step: SequenceStep, look: Style,
                          active: set, index: dict[str, int]) -> None:
        """Compact: a message from a participant to itself; the last one has room only at its left."""
        i = index[step.source]
        x, row, on = clip.x + lay.centers[i], clip.y + y, (i, y) in active
        line = "┄" if step.kind == "reply" else "─"
        left, right = (max(0, side - SELF_LOOP_WIDTH) for side in _sides(clip, lay, i))
        if 0 < i == len(lay.centers) - 1:
            start, detail = "┨" if on else "┤", truncate(step.detail, left)
            text = f"{truncate(step.text, left)} {ARROWS[E]}{line}"
            text_x, detail_x = x - str_width(text), x - SELF_LOOP_WIDTH - str_width(detail)
        else:
            start, detail = "┠" if on else "├", truncate(step.detail, right)
            text = f"{line}{ARROWS[W]} {truncate(step.text, right)}"
            text_x, detail_x = x + 1, x + SELF_LOOP_WIDTH + 1
        buf.put(x, row, start, (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)
        buf.put(text_x, row, text, (LABEL_STYLE | look).cell, clip)
        buf.put(detail_x, row + 1, detail, ASIDE_STYLE.cell, clip)

    def _self_message(self, buf: Buffer, clip: Rect, c: int, y: int, step: SequenceStep, look: Style, active: set,
                      index: dict[str, int]) -> None:
        dashed, cell = step.kind == "reply", (EDGE_STYLE | look).cell
        x, top = clip.x + c, clip.y + y + SELF_TEXT_ROW
        on = (index[step.source], y + SELF_TEXT_ROW) in active
        buf.put(x, top, "┠" if on else "├", (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)
        buf.put(x + 1, top, ("┄" if dashed else "─") + "┐", cell, clip)
        buf.put(x + SELF_LOOP_WIDTH + 1, top, step.text, (LABEL_STYLE | look).cell, clip)
        buf.put(x + 2, top + 1, "┆" if dashed else "│", cell, clip)
        buf.put(x + SELF_LOOP_WIDTH + 1, top + 1, step.detail, ASIDE_STYLE.cell, clip)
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
        if self.compact:
            self._names(buf, clip, lay, details)
            return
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

    def _names(self, buf: Buffer, clip: Rect, lay: SequenceLayout, details: dict[str, str]) -> None:
        """Compact: the participants with no boxes, each with its detail below."""
        count = len(lay.centers)
        for i, (name, c, w) in enumerate(zip(self.sequence.participants, lay.centers, lay.widths, strict=True)):
            looks = (Style(bold=True) | self._look(name)).cell, ASIDE_STYLE.cell
            for y, (text, cell) in enumerate(zip((name, details.get(name, "")), looks, strict=True)):
                text = truncate(text, w)
                buf.put(clip.x + start_column(i, count, c, str_width(text)), clip.y + y, text, cell, clip)
            self._target(buf, name, Rect(clip.x + start_column(i, count, c, w), clip.y, w, lay.head))
