"""Diagrams written as text (flowchart and sequence, redrawn while you type) or built in code: a Graph drawn by
GraphView and a Sequence drawn by SequenceView, also as a SIP call that grows, in the compact form: mark a step to
read its message, and show the address and the codec of its SDP under the arrow."""

from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache

from .... import (
    Code,
    Col,
    Diagram,
    Field,
    Graph,
    GraphEdge,
    GraphNode,
    GraphView,
    Model,
    Panel,
    Row,
    Sequence,
    SequenceView,
    Tabs,
    Text,
    TextArea,
    Update,
    Viewport,
)
from ...page import Page

SAMPLES = (
    ("Flow", """\
flow right
  A[Start] --> B{Ready?}
  B -->|yes| C(Send)
  B -.->|no| D((End))"""),
    ("Sequence", """\
sequence
  Client -> API: GET /users
  API -> Database: SELECT
  Database --> API: rows
  API --> Client: 200 OK
  note API: cached for 60 s"""),
)
GRAPH = Graph(direction="right").add(
    GraphNode("draft", "Draft"), GraphNode("review", "Review", shape="diamond"),
    GraphNode("done", "Done", shape="round"), GraphEdge("draft", "review"), GraphEdge("review", "done", "ok"),
    GraphEdge("review", "draft", "fix", kind="dotted"))
CALLS = (Sequence(("App", "Worker")).message("App", "Worker", "start").note("Worker", "runs in a thread")
         .reply("Worker", "App", "done"))
ALICE, PROXY, BOB = "10.0.0.1", "10.0.0.2", "10.0.0.3"
CALL = (Sequence().detail("Alice", ALICE).detail("Proxy", PROXY).detail("Bob", BOB)
        .message("Alice", "Proxy", "INVITE", aside="+0.000")
        .reply("Proxy", "Alice", "100 Trying", aside="+0.004", style="$muted")
        .message("Proxy", "Bob", "INVITE", aside="+0.006")
        .reply("Bob", "Proxy", "200 OK", aside="+2.310", style="$success")
        .reply("Proxy", "Alice", "200 OK", aside="+2.314", style="$success")
        .message("Alice", "Bob", "ACK", aside="+2.340")
        .stream("Alice", "Bob", "RTP", aside="+2.360", style="$secondary")
        .message("Alice", "Bob", "DTMF 5", aside="+9.120", style="$warning")
        .reply("Bob", "Alice", "200 OK", aside="+9.128", style="$success"))


def sip(start: str, cseq: str, *body: str, via: tuple[str, ...] = (ALICE,)) -> str:
    """A SIP message, with a Via for each host the request went through. `c` is short for Content-Type."""
    return "\n".join((start, *(f"Via: SIP/2.0/UDP {host}" for host in via), f"From: <sip:alice@{ALICE}>",
                      f"To: <sip:bob@{BOB}>", f"Call-ID: 7f3a@{ALICE}", f"CSeq: {cseq}", *body))


def sdp(host: str) -> tuple[str, ...]:
    return "c: application/sdp", "", "v=0", f"c=IN IP4 {host}", "m=audio 4000 RTP/AVP 0", "a=rtpmap:0 PCMU/8000"


def dtmf(digit: str, cseq: int) -> tuple[str, str]:
    """The INFO that carries a digit, and its answer."""
    info = sip(f"INFO sip:bob@{BOB} SIP/2.0", f"{cseq} INFO", "c: application/dtmf-relay", "",
               f"Signal={digit}", "Duration=160")
    return info, sip("SIP/2.0 200 OK", f"{cseq} INFO")


MESSAGES = (  # what each step of CALL carries
    sip(f"INVITE sip:bob@{BOB} SIP/2.0", "1 INVITE", *sdp(ALICE)),
    sip("SIP/2.0 100 Trying", "1 INVITE"),
    sip(f"INVITE sip:bob@{BOB} SIP/2.0", "1 INVITE", *sdp(ALICE), via=(PROXY, ALICE)),
    sip("SIP/2.0 200 OK", "1 INVITE", *sdp(BOB), via=(PROXY, ALICE)),
    sip("SIP/2.0 200 OK", "1 INVITE", *sdp(BOB)),
    sip(f"ACK sip:bob@{BOB} SIP/2.0", "1 ACK"),
    (f"RTP, both ways (no SIP message)\nAlice: {ALICE}:4000\nBob: {BOB}:4000\nPayload: 0 (PCMU/8000)\n"
     "Packets: 50 per second"),
    *dtmf("5", 2),
)
# (tab name, the code shown beside the drawing): the diagrams above, as they are built
BUILT = (
    ("Graph()", """\
Graph(direction="right").add(
  GraphNode("draft", "Draft"),
  GraphNode("review", "Review",
            shape="diamond"),
  GraphNode("done", "Done",
            shape="round"),
  GraphEdge("draft", "review"),
  GraphEdge("review", "done", "ok"),
  GraphEdge("review", "draft", "fix",
            kind="dotted"))"""),
    ("Sequence()", """\
Sequence(("App", "Worker"))
  .message("App", "Worker", "start")
  .note("Worker", "runs in a thread")
  .reply("Worker", "App", "done")"""),
    ("Ladder", """\
calls = (m.calls
  .detail("Alice", "10.0.0.1")
  .reply("Bob", "Alice", "200",
         aside="+2.314",
         style="$success")
  .stream("Alice", "Bob"))

Viewport(
  SequenceView(calls,
    selected_step=m.step,
    on_pick_step=mark_step,
    compact=True, sticky=True),
  anchor="bottom")"""),
)
NAMES = (*(name for name, _ in SAMPLES), *(name for name, _ in BUILT))
EDITOR_WIDTH = "35%"  # the drawing gets the rest
CODE_WIDTH = "45%"  # the code of a diagram built in code needs more columns than the text of a written one
WRITTEN_HINT = "edit the text: the drawing follows · click a node to mark it · f2 switches the sample"
BUILT_HINT = "built in code · ←/→ and enter, or a click, mark a node · f2 switches the sample"
MESSAGE_WIDTH = 35  # the longest line of a message; the ladder gets the rest
LADDER_HINT = "↑/↓ or a click open a message · d shows its SDP · s moves it · m sends a digit · f2 switches the sample"
LADDER = len(NAMES) - 1
DIGITS = "1234567890*#"  # what `m` sends, one after the other
MEDIA = ("message", "address", "codec", "address and codec")  # what `d` shows under the arrows
SDP = re.compile(r"^c=IN IP4 (?P<host>\S+)\nm=audio (?P<port>\d+) .*\na=rtpmap:\d+ (?P<codec>[^/\s]+)", re.MULTILINE)
HEIGHT = 16  # fixed height: the code sample stays visible below


class State(Model):
    sample: int = 0
    source: Field = Field(SAMPLES[0][1], multiline=True)
    selected: str | None = None
    calls: Sequence = CALL
    messages: tuple[str, ...] = MESSAGES  # one per step of `calls`
    step: int | None = None
    message_right: bool = False
    media: int = 0  # index in MEDIA

    @property
    def ladder(self) -> bool:
        return self.sample == LADDER

    @property
    def written(self) -> bool:
        """The open tab is a diagram written as text (the others are built in code)."""
        return self.sample < len(SAMPLES)

    def show(self, sample: int) -> State:
        source = SAMPLES[sample][1] if sample < len(SAMPLES) else self.source.value
        return self.set(sample=sample, source=Field(source, multiline=True), selected=None, step=None)


def show_sample(s: State, sample: int) -> State:
    return s.show(sample)


def mark(s: State, node: str) -> State:
    return s.set(selected=node)


def mark_step(s: State, step: int) -> State:
    return s.set(step=step)


def media_text(message: str, media: int) -> str:
    """The part of the SDP of a message that goes under its arrow ("" without one)."""
    found = SDP.search(message)
    if found is None or not media:
        return ""
    address, codec = f"{found['host']}:{found['port']}", found["codec"]
    return (address, codec, f"{address} {codec}")[media - 1]


@lru_cache(maxsize=1)  # the same sequence keeps its layout from frame to frame
def with_media(calls: Sequence, messages: tuple[str, ...], media: int) -> Sequence:
    """The calls with the SDP of each message under its arrow."""
    return replace(calls, steps=tuple(replace(step, detail=media_text(message, media))
                                      for step, message in zip(calls.steps, messages, strict=True)))


def side_panel(s: State, code: str, width: int | str = CODE_WIDTH) -> Panel:
    """The message of the marked step; the code while none is marked."""
    if s.step is None:
        return Panel(Code(code, "python", line_numbers=False), title="code", width=width)
    return Panel(Code(s.messages[s.step], "sip", line_numbers=False), title="message", width=width)


def ladder(s: State) -> Panel:
    about = "no step marked" if s.step is None else f"step {s.step}: {s.calls.steps[s.step].text}"
    steps = SequenceView(with_media(s.calls, s.messages, s.media), selected_step=s.step, on_pick_step=mark_step,
                         compact=True, sticky=True, key="ladder")
    return Panel(Viewport(steps, anchor="bottom", grow=1, key="calls"), title="SequenceView", subtitle=about, grow=1)


def built(s: State):
    """The code of a diagram built with the classes, and its view."""
    name, code = BUILT[s.sample - len(SAMPLES)]
    if s.ladder:
        panels = side_panel(s, code, MESSAGE_WIDTH), ladder(s)
        yield from reversed(panels) if s.message_right else panels
        return
    yield side_panel(s, code)
    with Panel(title="GraphView" if name == "Graph()" else "SequenceView", grow=1):
        if name == "Graph()":
            yield GraphView(GRAPH, selected=s.selected, on_pick=mark)
        else:
            yield SequenceView(CALLS, selected=s.selected, on_pick=mark)


def view(s: State):
    with Col(gap=1):
        yield Tabs(NAMES, s.sample, on_change=show_sample)
        with Row(gap=1, height=HEIGHT):
            if s.written:
                with Panel(title="text", width=EDITOR_WIDTH):
                    yield TextArea(s.source)
                with Panel(title="drawing", grow=1):
                    yield Diagram(s.source.value, selected=s.selected, on_pick=mark)
            else:
                yield from built(s)
        yield Text(WRITTEN_HINT if s.written else LADDER_HINT if s.ladder else BUILT_HINT, style="$muted")


update = Update()


@update.key("f2", help="switch sample")
def next_sample(s: State) -> State:
    return s.show((s.sample + 1) % len(NAMES))


@update.key("s", help="message on the other side", when="ladder")
def switch_side(s: State) -> State:
    return s.set(message_right=not s.message_right)


@update.key("d", help="SDP under the arrows", when="ladder")
def next_media(s: State) -> State:
    """The message alone, then the address and port of its SDP, the codec, and both."""
    return s.set(media=(s.media + 1) % len(MEDIA))


@update.key("m", help="send a DTMF digit", when="ladder")
def send_digit(s: State) -> State:
    """The INFO with the digit and its answer; the mark goes along when it is on the last step."""
    sent = (len(s.calls.steps) - len(CALL.steps)) // 2
    digit, second = DIGITS[sent % len(DIGITS)], 10 + sent
    calls = (s.calls.message("Alice", "Bob", f"DTMF {digit}", aside=f"+{second}.000", style="$warning")
             .reply("Bob", "Alice", "200 OK", aside=f"+{second}.008", style="$success"))
    step = len(calls.steps) - 1 if s.step == len(s.calls.steps) - 1 else s.step
    return s.set(calls=calls, messages=(*s.messages, *dtmf(digit, sent + 3)), step=step)


PAGE = Page("Diagrams", "Visual", "flowchart and sequence as text", view, '''
Diagram("""
flow right
  A[Start] --> B{Decision}
  B -->|yes| C(Process)
""", selected=m.node, on_pick=mark)     # mark(m, "B"): a click or ←/→ and enter
GraphView(Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b")))  # in code
seq = Sequence(("Client", "API")).message("Client", "API", "GET", aside="+0.213")
SequenceView(seq, compact=True, selected_step=m.step, on_pick_step=pick)
''', State(), update)
