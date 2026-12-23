"""HTTP and SIP messages in `Code`: start line, headers and body."""

from __future__ import annotations

import pytest

from tuitela.render.style import EMPTY, Style
from tuitela.render.syntax import STYLES, highlight_line


def colored(line: str, language: str = "sip") -> dict[str, Style]:
    spans = highlight_line(line, language)
    assert "".join(text for text, _ in spans) == line
    return {text: style for text, style in spans if style != EMPTY}


@pytest.mark.parametrize(("line", "expected"), [
    ("INVITE sip:bob@example.com SIP/2.0",
     {"INVITE": "keyword", "sip:bob@example.com": "string", "SIP/2.0": "directive"}),
    ("SIP/2.0 200 OK", {"SIP/2.0": "directive", "200": "number"}),
    ("Via: SIP/2.0/UDP 192.0.2.1", {"Via": "func", "SIP/2.0/UDP": "directive", "192.0.2.1": "number"}),
    ("From: <sip:alice@example.com>", {"From": "func", "<sip:alice@example.com>": "string"}),
    ("CSeq: 2 INFO", {"CSeq": "func", "2": "number"}),
    ("Signal=5", {"Signal": "func", "5": "number"}),
])
def test_the_parts_of_a_sip_message_have_their_colors(line, expected):
    assert colored(line) == {text: STYLES[name] for text, name in expected.items()}


def test_an_http_message_is_the_same_language():
    assert colored("GET /users HTTP/1.1", "http") == {"GET": STYLES["keyword"], "HTTP/1.1": STYLES["directive"]}
