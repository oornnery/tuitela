"""SequenceView(compact=True): a row per step with the text in the arrow, across the width it is given."""

from __future__ import annotations

import pytest

from tuitela import App, Model, SequenceView, Viewport, render_to_string
from tuitela.graphics.sequence.layout import sequence_layout
from tuitela.graphics.sequence.model import Sequence, SequenceStep
from tuitela.render.node import render
from tuitela.testing import Tester

CALL = (Sequence().detail("Alice", "192.0.2.1:5060").detail("Bob", "192.0.2.9")
        .message("Alice", "Bob", "INVITE", aside="+0.000").reply("Bob", "Alice", "200 OK", aside="+0.140")
        .message("Alice", "Bob", aside="+0.150").stream("Alice", "Bob", "RTP"))
WIDE = """\
         Alice                   Bob
         192.0.2.1:5060    192.0.2.9
 +0.000  ├──────── INVITE ────────▶┃
 +0.140  │◀┄┄┄┄┄┄┄ 200 OK ┄┄┄┄┄┄┄┄┄┨
 +0.150  ├────────────────────────▶│
         │◀═════════ RTP ═════════▶│
         │                         │"""
THREE = (Sequence(("Alice", "Proxy", "Bob")).message("Alice", "Bob", "ACK").message("Proxy", "Bob", "BYE")
         .note("Alice", "on hold").note("Proxy", "n").message("Alice", "Alice", "timer").message("Bob", "Bob", "log"))


class Ladder(Model):
    calls: Sequence = CALL
    step: int | None = None
    who: str | None = None


def show(m: Ladder, step: int) -> Ladder:
    return m.set(step=step)


def name(m: Ladder, who: str) -> Ladder:
    return m.set(who=who)


def scrolled(m: Ladder):
    ladder = SequenceView(m.calls, selected=m.who, on_pick=name, selected_step=m.step, on_pick_step=show,
                          compact=True, sticky=True)
    return Viewport(ladder, anchor="bottom", scrollbar=False)


def drawn(seq: Sequence, width: int, height: int, **options) -> str:
    return "\n".join(line.rstrip() for line in
                     render_to_string(SequenceView(seq, compact=True, **options), width, height).split("\n"))


def test_a_row_per_step_with_the_addresses_on_top():
    assert drawn(CALL, 36, 7) == WIDE
    assert SequenceView(CALL, compact=True).measure(80)[1] == 7
    named = Sequence().message("192.0.2.1:5060", "192.0.2.9:5060", "BYE")
    assert drawn(named, 40, 3).split("\n")[0] == "192.0.2.1:5060            192.0.2.9:5060"


def test_the_ladder_takes_the_width_it_is_given():
    for width in (34, 50, 120):
        lines = drawn(CALL, width, 7).split("\n")
        assert len(lines[2]) == width and lines[0].endswith("Bob") and " INVITE " in lines[2]


def test_notes_and_messages_to_itself_take_a_row_too():
    lines = drawn(THREE, 36, 8).split("\n")
    assert lines[0].startswith("Alice") and lines[0].endswith("Bob") and "Proxy" in lines[0]
    assert "[on hold]" in lines[3] and "[n]" in lines[4]
    assert lines[5].startswith("├─◀ timer") and lines[6].endswith("log ▶─┤")
    assert all(len(line) == 36 for line in lines)


def test_long_notes_and_messages_to_itself_are_cut_at_the_side_they_grow_to():
    long = "waiting for the answer"
    seq = Sequence(("A", "B", "C"))
    for who in "ABC":
        seq = seq.note(who, long).message(who, who, long, aside="+1", detail=long)
    assert drawn(seq, 24, 10) == """\
     A      B          C
     [waiting for the …]
 +1  ├─◀ waiting for th…
     │   waiting for th…
     [waiting for …]   │
 +1  │      ├─◀ waiting…
     │      │   waiting…
     [waiting for the …]
 +1  waiting for th… ▶─┤
     waiting for th…   │"""


@pytest.mark.parametrize("width", range(4, 34))
def test_narrower_than_its_texts_it_cuts_them_and_keeps_both_lifelines(width):
    seq = Sequence().message("192.0.2.1:5060", "192.0.2.9:5060", "a rather long message")
    lines = drawn(seq, width, 3).split("\n")
    assert lines[1][0] == "├" and lines[1][-2:] == "▶│" and len(lines[1]) == width
    assert len(lines[0]) <= width
    if 12 <= width < 29:
        assert "…" in lines[1] and lines[0].count("…") == 2


def test_the_lines_of_a_frame_wrap_the_steps_inside():
    seq = Sequence().block("loop", "retry").message("A", "B", "x").end()
    lines = drawn(seq, 30, 5).split("\n")
    assert lines[1].startswith("┌─ loop retry ") and lines[1].endswith("┐")
    assert lines[2].startswith("│ ├──") and lines[2].endswith("▶│ │") and lines[3].endswith("┘")
    assert len(lines[1]) == len(lines[2]) == len(lines[3]) == 30


DETAILS = """\
A                    B
├────── INVITE ─────▶┃
│ 10.0.0.1:4000 PCMU ┃
│◀┄┄┄┄┄ 200 OK ┄┄┄┄┄┄┨
├─◀ timer            │
│   5 s              │
│                    │"""


def test_a_detail_goes_under_the_arrow():
    seq = (Sequence().message("A", "B", "INVITE", detail="10.0.0.1:4000 PCMU").reply("B", "A", "200 OK")
           .message("A", "A", "timer", detail="5 s"))
    assert drawn(seq, 22, 7) == DETAILS
    boxed = render_to_string(SequenceView(seq), 40, 14).split("\n")
    arrow = next(i for i, line in enumerate(boxed) if "▶" in line)
    assert "10.0.0.1:4000 PCMU" in boxed[arrow + 1] and "200 OK" in boxed[arrow + 2]
    assert any("│ 5 s" in line for line in boxed)
    assert "10.0.0.1…" in drawn(seq, 11, 7)
    for kind in ("note", "loop"):
        with pytest.raises(ValueError, match="has no detail"):
            SequenceStep(kind, "A" if kind == "note" else "", detail="x")


def test_the_marked_row_is_inverted_from_side_to_side():
    marked = render(SequenceView(CALL, compact=True, selected_step=1), 36, 7)
    plain = render(SequenceView(CALL, compact=True), 36, 7)
    assert marked.lines() == plain.lines()
    row = marked.styles[3 * 36: 4 * 36]
    assert len(set(row)) == 1 and row[0] not in plain.styles
    assert marked.styles[:3 * 36] == plain.styles[:3 * 36] and marked.styles[4 * 36:] == plain.styles[4 * 36:]


def test_a_gap_is_kept_above_each_step():
    assert sequence_layout(CALL, 1, compact=True).height == sequence_layout(CALL, compact=True).height + 4


def test_keys_and_clicks_pick_the_step_on_the_row_and_the_participant_on_top():
    seq = Sequence().detail("Alice", "192.0.2.1").participant("Bob")
    for i in range(40):
        seq = seq.message("Alice", "Bob", f"M{i:04}")
    t = Tester(App(Ladder(calls=seq), scrolled), (40, 10))
    assert "Alice" in t.screen().splitlines()[0] and "192.0.2.1" in t.screen().splitlines()[1]
    t.click(text="M0038")
    assert t.model.step == 38
    for step in range(37, -1, -1):
        t.press("up")
        assert t.model.step == step and f"M{step:04}" in "\n".join(t.screen().splitlines()[2:])
    t.click(text="Alice")
    assert t.model.who == "Alice" and t.model.step == 0


def test_another_width_shares_the_rows_of_the_layout():
    natural = sequence_layout(CALL, compact=True)
    wide = sequence_layout(CALL, compact=True, width=90)
    assert wide.width == 90 and wide.rows is natural.rows and wide.active is natural.active
    assert sequence_layout(CALL, compact=True, width=90) is wide
