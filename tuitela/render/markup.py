"""Rich-style markup: "[bold $primary]tuitela[/] · tasks".

`[style]` opens, `[/]` closes the last one opened, `\\[` writes a bracket.
Use it only with your own text: text coming from the user should go in `Text(...)`, which does not parse tags.
"""

from __future__ import annotations

import re
from functools import lru_cache

from .node import Text
from .style import EMPTY, Style, as_style

_TAG = re.compile(r"\\\[|\[(/?)([^\[\]]*)\]")


@lru_cache(maxsize=512)
def parse_markup(source: str) -> tuple[tuple[str, Style], ...]:
    spans: list[tuple[str, Style]] = []
    stack: list[Style] = [EMPTY]
    pos = 0
    buf: list[str] = []

    def flush() -> None:
        if buf:
            spans.append(("".join(buf), stack[-1]))
            buf.clear()

    for m in _TAG.finditer(source):
        buf.append(source[pos : m.start()])
        pos = m.end()
        if m.group(0) == "\\[":
            buf.append("[")
            continue
        closing, spec = m.group(1), m.group(2).strip()
        flush()
        if closing:
            if len(stack) == 1:
                raise ValueError(f"markup: [/{spec}] with no open tag in {source!r}")
            stack.pop()
        else:
            stack.append(stack[-1] | as_style(spec))
    buf.append(source[pos:])
    flush()
    return tuple((t, st) for t, st in spans if t)


def markup(source: str, **kwargs) -> Text:
    """Text from markup. Accepts the same arguments as Text (style, align, wrap, grow...)."""
    return Text(*parse_markup(source), **kwargs)
