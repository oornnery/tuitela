"""KeyParser: input cut at any byte (large pastes, SSH, mouse floods) gives the same events as one read; the
horizontal wheel is not a vertical scroll."""

import asyncio
import random

from tuitela import App, Model, Text
from tuitela.core.keys import ESC_DELAY, Click, Key, KeyParser, Paste, Scroll

SEQUENCES = (b"\x1b[A", b"\x1b[1;5C", b"\x1b[<0;3;4M", b"\x1b[<0;3;4m", b"\x1b[<64;1;1M", b"\x1b[200~hi\x1b[201~",
             b"\x1b[200~a\x1b[201\x1b[201~", b"a", "日".encode(), "😀".encode(), b"\x1b", b"\x1bO", b"\x1b[",
             b"\x1b[27;5;13~", b"\x1b[13;2u", b"\x1b[I", b"\x1b[O", b"\x1bOP", b"\x1bx", b"\r", b"\x7f", b"\x00",
             b"\x1b[3~", b"\xff", b"\xc3", b"\x1b]11;rgb:0000/0000/0000\x07", b"\x1b[?62c")
FUZZ_RUNS = 20000
MAX_CHUNK = 5


def chunked(data: bytes, cuts: list[int]) -> list:
    parser, events, start = KeyParser(), [], 0
    for cut in [*cuts, len(data)]:
        events += parser.feed(data[start:cut])
        start = cut
    return events + parser.flush()


def whole(data: bytes) -> list:
    parser = KeyParser()
    return parser.feed(data) + parser.flush()


def test_paste_end_marker_split_across_reads():
    parser = KeyParser()
    assert parser.feed(b"\x1b[200~hello\x1b[20") == []
    assert parser.feed(b"1~") == [Paste("hello")]
    assert parser.feed(b"q\x03") == [Key("q"), Key("ctrl+c")]


def test_a_paste_keeps_text_that_only_looks_like_the_end_marker():
    parser = KeyParser()
    assert parser.feed(b"\x1b[200~a\x1b[2") == []
    assert parser.feed(b"0x\x1b[201~") == [Paste("a\x1b[20x")]


def test_mouse_click_split_after_esc():
    parser = KeyParser()
    assert parser.feed(b"\x1b") == []
    assert parser.feed(b"[<0;3;4M") == [Click(2, 3)]


def test_f1_split_after_ss3():
    parser = KeyParser()
    assert parser.feed(b"\x1bO") == []
    assert parser.feed(b"P") == [Key("f1")]


def test_a_lone_esc_is_the_esc_key_once_flushed():
    parser = KeyParser()
    assert parser.feed(b"\x1b") == []
    assert parser.pending
    assert parser.flush() == [Key("esc")]
    assert not parser.pending and parser.flush() == []


def test_flush_reads_an_unfinished_introducer_as_alt():
    parser = KeyParser()
    assert parser.feed(b"\x1bO") == []
    assert parser.flush() == [Key("alt+O")]


def test_random_splits_give_the_same_events_as_one_read():
    for seed in range(FUZZ_RUNS):
        rng = random.Random(seed)
        if seed % 2:
            data = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 40)))
        else:
            data = b"".join(rng.choice(SEQUENCES) for _ in range(rng.randrange(1, 10)))
        cuts, at = [], 0
        while (at := at + rng.randrange(1, MAX_CHUNK)) < len(data):
            cuts.append(at)
        assert chunked(data, cuts) == whole(data), (data, cuts)


class Escapes(Model):
    count: int = 0


def count_escapes(model: Escapes, msg: object) -> Escapes:
    return model.set(count=model.count + 1) if msg == Key("esc") else model


def test_the_app_flushes_a_lone_esc_after_a_short_delay():
    async def script(pilot):
        pilot.app._term.feed(b"\x1b")
        await asyncio.sleep(ESC_DELAY * 4)
        await pilot.pause()
        assert pilot.model.count == 1

    App(Escapes(), count_escapes, lambda m: Text("x")).run(autopilot=script, headless=True)


def test_the_horizontal_wheel_scrolls_sideways_not_up_and_down():
    events = KeyParser().feed(b"\x1b[<66;1;1M\x1b[<67;1;1M\x1b[<64;1;1M\x1b[<65;1;1M")
    assert events == [Scroll(0, 0, -1, sideways=True), Scroll(0, 0, 1, sideways=True), Scroll(0, 0, -1),
                      Scroll(0, 0, 1)]
