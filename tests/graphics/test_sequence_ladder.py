"""SequenceView as a call ladder: a time column, a style per step, streams, picking a step and a ladder that grows."""

from __future__ import annotations

import pytest

from tuitela import App, Button, Col, Model, SequenceView, Style, Viewport, look, render_to_string
from tuitela.core.keys import Click, Key, Scroll
from tuitela.graphics.sequence.layout import sequence_layout
from tuitela.graphics.sequence.model import Sequence, SequenceStep
from tuitela.render.node import render
from tuitela.testing import Tester

CALL = (Sequence(("Alice", "Bob")).message("Alice", "Bob", "INVITE", aside="+0.000")
        .reply("Bob", "Alice", "200 OK", aside="+12.213", style="$success").message("Alice", "Bob", "ACK")
        .stream("Alice", "Bob", "RTP"))
LADDER = """\
          ┌───────┐   ┌─────┐
          │ Alice │   │ Bob │
          └───┬───┘   └──┬──┘
  +0.000      │  INVITE  │
              ├─────────▶┃
 +12.213      │  200 OK  ┃
              │◀┄┄┄┄┄┄┄┄┄┨
              │   ACK    │
              ├─────────▶│
              │   RTP    │
              │◀════════▶│
              │          │"""


class Ladder(Model):
    calls: Sequence = CALL
    step: int | None = None
    who: str | None = None


def show(m: Ladder, step: int) -> Ladder:
    return m.set(step=step)


def name(m: Ladder, who: str) -> Ladder:
    return m.set(who=who)


def view(m: Ladder):
    return Col(SequenceView(m.calls, selected_step=m.step, on_pick_step=show))


def both(m: Ladder):
    return Col(SequenceView(m.calls, selected=m.who, on_pick=name, selected_step=m.step, on_pick_step=show))


def long_call(n: int) -> Sequence:
    seq = Sequence(("Alice", "Bob"))
    for i in range(n):
        seq = seq.message("Alice", "Bob", f"M{i:04}")
    return seq


def grow(m: Ladder, msg: object) -> Ladder:
    """One more step for "more" (the mark goes along when it is on the last one); "first" marks the first step."""
    if msg == "first":
        return m.set(step=next(i for i, s in enumerate(m.calls.steps) if s.names))
    if msg != "more":
        return m
    last = len(m.calls.steps) - 1
    calls = m.calls.message("Alice", "Bob", f"M{last + 1:04}")
    return m.set(calls=calls, step=last + 1 if m.step == last else m.step)


# ---------------------------------------------------------------- drawing


def drawn(seq: Sequence, **options) -> str:
    lay = sequence_layout(seq, options.get("gap", 0))
    return render_to_string(SequenceView(seq, **options), lay.width, lay.height)


def test_ladder_with_a_time_column_and_a_stream():
    assert drawn(CALL) == LADDER


def test_the_time_column_takes_room_only_when_a_step_has_one():
    plain = Sequence().message("A", "B", "x")
    timed = Sequence().message("A", "B", "x", aside="+1")
    assert sequence_layout(timed).width == sequence_layout(plain).width + 5
    assert [line[5:] for line in drawn(timed).splitlines()] == drawn(plain).splitlines()


def test_the_time_is_on_the_row_of_the_text_in_every_kind_of_step():
    seq = (Sequence().message("A", "B", "one", aside="t1").message("B", "B", "two", aside="t2")
           .note("A", "three", aside="t3").block("loop", "l").reply("B", "A", "four", aside="t4").end())
    rows = drawn(seq).splitlines()
    for text, time in (("one", "t1"), ("two", "t2"), ("three", "t3"), ("four", "t4")):
        assert next(row for row in rows if text in row).startswith(f" {time} ")  # a column free at its left


def cell_of(buf, text: str) -> tuple:
    y, line = next((y, line) for y, line in enumerate(buf.lines()) if text in line)
    return buf.styles[y * buf.w + line.index(text)]


def test_a_step_style_covers_its_text_and_arrow_and_takes_theme_tokens():
    seq = (Sequence().message("A", "B", "plain").reply("B", "A", "busy", style="$error")
           .message("B", "B", "again", style=Style(fg="$warning")).note("A", "seen", style="$success"))
    lay = sequence_layout(seq)
    buf = render(SequenceView(seq), lay.width, lay.height)
    error, warning = Style(fg="$error").cell[0], Style(fg="$warning").cell[0]
    assert cell_of(buf, "busy")[0] == error and cell_of(buf, "◀┄")[0] == error
    assert cell_of(buf, "again")[0] == warning and cell_of(buf, "┐ again")[0] == warning
    assert cell_of(buf, "seen")[0] == Style(fg="$success").cell[0]
    assert cell_of(buf, "plain")[0] == Style(fg="$fg").cell[0]


def test_a_stream_crosses_the_lifelines_between_its_ends():
    seq = Sequence(("A", "B", "C")).stream("C", "A", "media")
    assert "◀══" in drawn(seq) and "╪" in drawn(seq) and "══▶" in drawn(seq)


def test_new_options_are_validated():
    with pytest.raises(ValueError, match="two participants"):
        SequenceStep("stream", "A", "A")
    with pytest.raises(ValueError, match="single line"):
        SequenceStep("message", "A", "B", aside="a\nb")
    with pytest.raises(ValueError, match="no aside"):
        SequenceStep("loop", aside="+1")
    with pytest.raises(TypeError, match="invalid style"):
        SequenceStep("message", "A", "B", style=3)  # ty: ignore[invalid-argument-type]


# ---------------------------------------------------------------- picking a step


def test_keys_pick_the_steps_and_skip_the_block_markers():
    calls = Sequence().message("A", "B", "one").block("loop", "l").message("A", "B", "two").end().note("A", "three")
    t = Tester(App(Ladder(calls=calls), view), (40, 20))
    seen = []
    for _ in range(4):
        t.press("down")
        seen.append(t.model.step)
    assert seen == [0, 2, 4, 4]  # stops at the last
    t.press("up")
    assert t.model.step == 2


def test_up_starts_at_the_last_step():
    t = Tester(App(Ladder(), view), (40, 20))
    t.press("up")
    assert t.model.step == 3


def test_keys_read_together_each_move_one_step():
    t = Tester(App(Ladder(), view), (40, 20))
    t.batch(Key("down"), Key("down"), Key("down"))
    assert t.model.step == 2


def test_enter_calls_again_with_the_marked_step():
    picked = []

    def note_it(m: Ladder, step: int) -> Ladder:
        picked.append(step)
        return m.set(step=step)

    def watched(m: Ladder):
        return Col(SequenceView(m.calls, selected_step=m.step, on_pick_step=note_it))

    t = Tester(App(Ladder(), watched), (40, 20))
    t.press("enter")  # nothing marked yet
    assert picked == []
    t.press("down", "enter")
    assert picked == [0, 0]


def test_a_click_anywhere_on_the_rows_of_a_step_picks_it():
    t = Tester(App(Ladder(), view), (40, 20))
    t.click(text="200 OK")
    assert t.model.step == 1
    t.send(Click(0, 8))  # the arrow row of the ACK, in the time column
    assert t.model.step == 2


def test_a_click_on_a_block_marker_or_a_participant_picks_no_step():
    calls = Sequence().block("loop", "again").message("A", "B", "one").end()
    t = Tester(App(Ladder(calls=calls), view), (40, 20))
    t.click(text="again")
    t.click(text="A")
    assert t.model.step is None


def test_the_marked_step_is_highlighted_and_keeps_its_color():
    lay = sequence_layout(CALL)
    buf = render(SequenceView(CALL, selected_step=1), lay.width, lay.height)
    surface = Style(bg="$surface").cell[1]
    assert cell_of(buf, "200 OK")[:2] == (Style(fg="$success").cell[0], surface)
    assert cell_of(buf, "+12.213")[1] == surface
    assert cell_of(buf, "INVITE")[1] != surface
    plain = render(SequenceView(CALL, selected_step=0), lay.width, lay.height)
    assert cell_of(plain, "INVITE")[0] == Style(fg="$primary").cell[0]


@pytest.mark.parametrize("step", [None, -1, 1, 99])
def test_a_step_that_cannot_be_marked_changes_nothing(step):
    seq = Sequence().message("A", "B", "one").block("loop", "l").message("A", "B", "two").end()
    lay = sequence_layout(seq)
    buf = render(SequenceView(seq, selected_step=step), lay.width, lay.height)
    assert buf.styles == render(SequenceView(seq), lay.width, lay.height).styles


def test_steps_and_participants_are_picked_side_by_side():
    t = Tester(App(Ladder(), both), (40, 20))
    t.press("down", "right", "enter")  # enter goes to what the keys moved last
    assert (t.model.step, t.model.who) == (0, "Bob")
    t.press("left", "down", "enter")
    assert (t.model.step, t.model.who) == (1, "Bob")
    t.click(text="Alice")
    assert (t.model.step, t.model.who) == (1, "Alice")


def test_picking_steps_leaves_the_participants_alone():
    t = Tester(App(Ladder(), view), (40, 20))
    marked = Style(fg="$secondary").cell[0]
    assert t.focus is not None and cell_of(t.app._last, "Alice")[0] != marked


# ---------------------------------------------------------------- a ladder that grows, in a Viewport


def scrolled(m: Ladder):
    return Viewport(SequenceView(m.calls, selected_step=m.step, on_pick_step=show), anchor="bottom", grow=1)


def beside(m: Ladder):
    """The mark is moved from outside the Viewport, which does not have the focus."""
    return Col(Button("next", on_click=skip, key="next"),
               Viewport(SequenceView(m.calls, selected_step=m.step, on_pick_step=show), grow=1))


def skip(m: Ladder) -> Ladder:
    return m.set(step=(m.step or 0) + 30)


def test_a_viewport_at_the_bottom_follows_the_end():
    t = Tester(App(Ladder(calls=long_call(50)), grow, scrolled), (40, 12))
    assert "M0049" in t.screen()
    t.send("more").send("more")
    assert "M0051" in t.screen()


def test_the_marked_step_stays_in_view_as_the_keys_move_it():
    t = Tester(App(Ladder(calls=long_call(50)), grow, scrolled), (40, 12))
    for _ in range(20):
        t.press("up")
        assert f"M{t.model.step:04}" in t.screen()
    assert t.model.step == 30


def test_new_steps_do_not_pull_back_a_window_scrolled_away_from_the_marked_step():
    t = Tester(App(Ladder(calls=long_call(50), step=25), grow, scrolled), (40, 12))
    assert "M0025" in t.screen()
    for _ in range(40):
        t.send(Scroll(5, 5, 1))
    assert "M0025" not in t.screen() and "M0049" in t.screen()
    t.send("more").send("more")
    assert "M0025" not in t.screen() and "M0051" in t.screen()
    t.batch(Scroll(5, 5, -1), "more")  # the wheel and a new step read together
    assert "M0025" not in t.screen()
    t.press("up")  # moving the mark brings it back
    assert "M0024" in t.screen()


def test_a_marked_step_in_view_stays_there_as_steps_arrive_and_the_window_shrinks():
    t = Tester(App(Ladder(calls=long_call(50), step=25), grow, scrolled), (40, 12))
    for _ in range(20):
        t.send("more")
        assert "M0025" in t.screen()
    for height in (10, 8, 6, 14):
        t.resize(40, height)
        assert "M0025" in t.screen()


@pytest.mark.parametrize("start", [Sequence(), Sequence().block("loop", "again")])
def test_the_first_step_comes_into_view_with_the_participants(start):
    calls = Sequence(("Alice", "Bob"), start.steps + long_call(50).steps)
    t = Tester(App(Ladder(calls=calls), grow, scrolled), (40, 12))
    t.send("first")
    assert "M0000" in t.screen() and "Alice" in t.screen()


def test_new_steps_do_not_push_the_marked_one_out_of_view():
    t = Tester(App(Ladder(calls=long_call(50), step=30), grow, scrolled), (40, 12))
    for _ in range(20):
        t.send("more")
    assert t.model.step == 30 and "M0030" in t.screen()


def test_a_mark_on_the_last_step_follows_the_end():
    t = Tester(App(Ladder(calls=long_call(50), step=49), grow, scrolled), (40, 12))
    for _ in range(5):
        t.send("more")
    assert t.model.step == 54 and "M0054" in t.screen()


def test_the_wheel_still_scrolls_away_from_the_marked_step():
    t = Tester(App(Ladder(calls=long_call(50), step=49), grow, scrolled), (40, 12))
    for _ in range(10):
        t.scroll(-1)
    assert "M0049" not in t.screen()
    t.press("up")
    assert "M0048" in t.screen()


def test_a_mark_moved_by_the_app_comes_into_view_without_the_focus():
    t = Tester(App(Ladder(calls=long_call(100)), beside), (40, 12))
    t.press("enter", "enter")
    assert t.model.step == 60 and "M0060" in t.screen()


def test_a_ladder_that_takes_the_focus_stays_where_it_was_scrolled():
    t = Tester(App(Ladder(calls=long_call(100)), beside), (40, 12))
    for _ in range(10):
        t.send(Scroll(5, 5, 1))
    before = t.screen().splitlines()[1:]
    t.press("tab")
    assert t.screen().splitlines()[1:] == before and "Alice" not in t.screen()


def test_a_click_in_a_scrolled_ladder_picks_the_step_under_it():
    t = Tester(App(Ladder(calls=long_call(50)), grow, scrolled), (40, 12))
    t.click(text="M0047")
    assert t.model.step == 47


# ---------------------------------------------------------------- large ladders


def test_a_frame_draws_only_the_steps_in_the_window(monkeypatch):
    drawn_steps = []
    whole = SequenceView._step

    def counted(self, *args) -> None:
        drawn_steps.append(args)
        whole(self, *args)

    monkeypatch.setattr(SequenceView, "_step", counted)
    t = Tester(App(Ladder(calls=long_call(2000)), grow, scrolled), (40, 12))
    drawn_steps.clear()
    t.send("tick")
    assert 0 < len(drawn_steps) <= 12


def test_an_append_validates_only_the_new_step(monkeypatch):
    seq = long_call(100)
    checked = []
    whole = Sequence.__post_init__

    def counted(self) -> None:
        checked.append(self)
        whole(self)

    monkeypatch.setattr(Sequence, "__post_init__", counted)
    more = seq.reply("Bob", "Alice", "ok")
    assert not checked and len(more.steps) == 101 and len(seq.steps) == 100
    assert more == Sequence(more.participants, more.steps)
    assert seq.message("Bob", "Carol").participants == ("Alice", "Bob", "Carol")


def test_a_window_draws_the_same_cells_as_the_whole_ladder():
    seq = Sequence()
    for _ in range(4):
        seq = (seq.message("A", "B", "go", aside="+1").block("alt", "ok").reply("B", "A", "yes").otherwise("no")
               .message("B", "B", "self").end().note("B", "n").stream("A", "B", "m"))
    lay = sequence_layout(seq)
    whole = drawn(seq).split("\n")
    for top in range(lay.height - 7):
        shown = render_to_string(Viewport(SequenceView(seq), top, scrollbar=False), lay.width, 7).split("\n")
        assert shown == whole[top: top + 7], top


# ---------------------------------------------------------------- details, gap and participants that stay


ADDRESSES = """\
┌───────────┐  ┌─────┐
│   Alice   │  │ Bob │
│ 192.0.2.1 │  │     │
└─────┬─────┘  └──┬──┘
      │           │
      │  INVITE   │
      ├──────────▶│
      │           │"""


def sticky(m: Ladder):
    calls = m.calls.detail("Alice", "192.0.2.1")
    ladder = SequenceView(calls, selected=m.who, on_pick=name, selected_step=m.step, on_pick_step=show, gap=1,
                          sticky=True)
    return Viewport(ladder, anchor="bottom")


def test_a_detail_under_the_name_and_a_gap_above_the_step():
    seq = Sequence(("Alice", "Bob")).detail("Alice", "192.0.2.1").message("Alice", "Bob", "INVITE")
    assert drawn(seq, gap=1) == ADDRESSES
    assert seq.detail("Alice", "").details == ()
    assert Sequence().detail("Carol", "x").participants == ("Carol",)
    with pytest.raises(ValueError, match="invalid detail"):
        Sequence(("A",), details=(("B", "x"),))
    with pytest.raises(ValueError, match="gap"):
        SequenceView(seq, gap=-1)


def test_the_gap_does_not_double_the_blank_row_of_a_note():
    seq = Sequence().message("A", "B", "x").note("A", "n").block("loop").message("A", "A", "y").end()
    plain, spaced = sequence_layout(seq), sequence_layout(seq, 1)
    assert spaced.height == plain.height + 1  # only the message had none


def test_sticky_participants_stay_above_the_steps():
    t = Tester(App(Ladder(calls=long_call(40)), grow, sticky), (40, 14))
    lines = t.screen().splitlines()
    assert "Alice" in lines[1] and "192.0.2.1" in lines[2] and "M0039" in t.screen()
    t.press("up")
    for _ in range(39):  # whatever the step, it is whole under the participants
        t.press("up")
        lines = t.screen().splitlines()
        assert "Alice" in lines[1]
        assert next(i for i, line in enumerate(lines) if f"M{t.model.step:04}" in line) >= 5
    assert t.model.step == 0


def test_a_click_under_sticky_participants_takes_what_is_seen():
    t = Tester(App(Ladder(calls=long_call(40)), grow, sticky), (40, 14))
    t.click(text="M0038")
    assert t.model.step == 38
    t.click(text="Alice")
    assert t.model.who == "Alice" and t.model.step == 38


def test_the_participants_have_the_border_of_the_library():
    before = look.border
    try:
        look.set(border="rounded")
        assert drawn(CALL).splitlines()[0].strip().startswith("╭")
    finally:
        look.set(border=before)
