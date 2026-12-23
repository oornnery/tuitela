"""Tool calls as text: the arguments on one line, and a result in a few words."""

from __future__ import annotations

import json

from .state import counted

ARG_CHARS = 60  # of each argument of a tool call: a file being written does not fill the screen
RESULT_CHARS = 80  # of a result of one line


def arguments(args: str) -> dict[str, str] | None:
    """The arguments of a tool call, each as text; None when they are not a JSON object."""
    try:
        given = json.loads(args)
    except ValueError:
        return None
    return {name: str(value) for name, value in given.items()} if isinstance(given, dict) else None


def plain_args(args: str) -> str:
    """The arguments on one line: {"path": "a.py"} -> a.py, several -> path=a.py, limit=20. A long one is cut, but
    never a command: this line can be the only record of what ran."""
    given = arguments(args)
    if given is None:
        return args
    texts = {name: " ".join(value.split()) for name, value in given.items()}
    short = {name: text if len(text) <= ARG_CHARS or name == "command" else f"{text[:ARG_CHARS]}…"
             for name, text in texts.items()}
    return next(iter(short.values())) if len(short) == 1 else ", ".join(f"{k}={v}" for k, v in short.items())


def short_result(content: str) -> str:
    """"12 lines", or the text itself when it is a single line."""
    text = content.strip()
    lines = text.count("\n") + 1
    return counted(lines, "line") if lines > 1 else text[:RESULT_CHARS]
