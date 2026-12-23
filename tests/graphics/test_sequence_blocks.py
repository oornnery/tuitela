"""Sequence diagram blocks: loop, alt/else and opt frames around the steps."""

import pytest

from tuitela import render_to_string
from tuitela.graphics.diagram import Diagram, parse_diagram
from tuitela.graphics.sequence.layout import sequence_layout
from tuitela.graphics.sequence.model import Sequence, SequenceStep, activations
from tuitela.graphics.sequence.view import SequenceView

NESTED = """sequenceDiagram
  Client->>API: login
  loop every minute
    API->>DB: ping
    DB-->>API: ok
  end
  alt found
    API-->>Client: 200
    opt cached
      API->>API: store
    end
  else missing user
    API-->>Client: 404
  end
"""


def sequence(source: str) -> Sequence:
    """A diagram the test knows is a sequence."""
    found = parse_diagram(source)
    assert isinstance(found, Sequence)
    return found

def lines(seq: Sequence) -> list[str]:
    lay = sequence_layout(seq)
    return render_to_string(SequenceView(seq), lay.width, lay.height).split("\n")


def test_builder_adds_markers_without_participants_and_stays_immutable():
    s = Sequence().message("A", "B", "hi")
    looped = s.block("loop", "retry").message("A", "B", "again").end()
    assert s.steps == (SequenceStep("message", "A", "B", "hi"),)
    assert [st.kind for st in looped.steps] == ["message", "loop", "message", "end"]
    assert looped.participants == ("A", "B") and looped.steps[1].text == "retry"


def test_builder_rejects_misplaced_else_and_end():
    with pytest.raises(ValueError, match="'else' outside an 'alt'"):
        Sequence().block("loop").otherwise("no")
    with pytest.raises(ValueError, match="'end' without an open block"):
        Sequence().end()
    with pytest.raises(ValueError, match="unknown block"):
        Sequence().block("par")
    with pytest.raises(ValueError, match="no participants"):
        SequenceStep("loop", "A")


def test_parse_nested_blocks():
    s = sequence(NESTED)
    assert [(st.kind, st.text) for st in s.steps if st.kind in ("loop", "alt", "opt", "else", "end")] == [
        ("loop", "every minute"), ("end", ""), ("alt", "found"), ("opt", "cached"), ("end", ""),
        ("else", "missing user"), ("end", "")]


@pytest.mark.parametrize(("source", "message"), [
    ("sequence\n  A -> B: x\n  end", "line 3: 'end' without an open block"),
    ("sequence\n  loop again\n  A -> B: x", "line 2: 'loop' has no 'end'"),
    ("sequence\n  opt maybe\n  else no\n  end", "line 3: 'else' outside an 'alt'"),
    ("sequence\n  par together", "line 2: 'par' is not supported yet"),
    ("sequence\n  critical x", "line 2: 'critical' is not supported yet"),
])
def test_block_syntax_errors(source, message):
    with pytest.raises(ValueError, match=message):
        parse_diagram(source)


def test_loop_frame_wraps_its_steps_with_a_labeled_top():
    seq = Sequence().message("A", "B", "x").block("loop", "every second").message("A", "B", "ping").end()
    out = lines(seq)
    lay = sequence_layout(seq)
    (frame,) = lay.frames
    assert frame.top == lay.rows[1] and frame.bottom == lay.rows[2] + 2
    assert out[frame.top].lstrip().startswith("┌─ loop every second ")
    assert out[frame.bottom].strip().startswith("└") and out[frame.bottom].rstrip().endswith("┘")
    assert all(out[y][frame.left] == "│" for y in range(frame.top + 1, frame.bottom))
    assert "ping" in out[lay.rows[2]]


def test_lifelines_cross_the_frame_lines():
    seq = Sequence(("A", "B")).block("opt").message("A", "B", "go").end()
    lay = sequence_layout(seq)
    out = lines(seq)
    assert [out[lay.frames[0].bottom][c] for c in lay.centers] == ["┼", "┼"]
    assert out[lay.frames[0].top][lay.centers[1]] == "┼"  # the caption covers the first lifeline


def test_alt_draws_a_dashed_else_divider():
    seq = (Sequence().block("alt", "ok").reply("B", "A", "200").otherwise("bad").reply("B", "A", "500").end())
    (frame,) = sequence_layout(seq).frames
    (divider,) = frame.dividers
    assert divider[1] == "bad"
    row = lines(seq)[divider[0]]
    assert "├┄ else bad ┄" in row and row.rstrip().endswith("┤")


def test_nested_frames_sit_inside_their_parent():
    lay = sequence_layout(sequence(NESTED))
    by_kind = {f.kind: f for f in lay.frames}
    alt, opt = by_kind["alt"], by_kind["opt"]
    assert alt.left < opt.left and opt.right < alt.right and alt.top < opt.top and opt.bottom < alt.bottom
    assert lay.width >= max(f.right for f in lay.frames) + 1
    out = render_to_string(Diagram(NESTED), lay.width, lay.height)
    assert "loop every minute" in out and "opt cached" in out and "else missing user" in out


def test_activations_ignore_markers_and_keep_their_rows():
    seq = sequence(NESTED)
    assert ("DB", 2, 3) in activations(seq)
    lay = sequence_layout(seq)
    assert len(lay.rows) == len(seq.steps)


def test_open_block_closes_at_the_bottom():
    seq = Sequence().block("loop", "forever").message("A", "B", "tick")
    lay = sequence_layout(seq)
    (frame,) = lay.frames
    assert frame.bottom == lay.height - 2
    assert lines(seq)[frame.bottom].strip().startswith("└")


def test_blocks_without_participants_draw_nothing():
    lay = sequence_layout(Sequence().block("loop", "idle").end())
    assert (lay.width, lay.height, lay.frames) == (0, 0, ())


def test_diagram_without_blocks_has_no_frames_or_margin():
    plain = Sequence().message("A", "B", "x")
    assert sequence_layout(plain).frames == ()
    assert lines(plain)[0].startswith("┌")
