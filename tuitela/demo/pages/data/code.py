"""Code: a read-only block highlighted by language, with line numbers that start anywhere, marked lines and a copy
button; and Diff with as many lines of context around each change as asked."""

from __future__ import annotations

from .... import Code, Col, Diff, Model, Panel, RadioGroup, Row, Text, Update
from ...page import Page

PYTHON = """def area(width: int, height: int) -> int:
    return width * height  # the marked line


print(area(3, 4))"""
JSON = """{
  "name": "tuitela",
  "tags": ["tui", "python"],
  "stable": false
}"""
TOML = """[project]
name = "tuitela"
requires-python = ">=3.10"
dependencies = []"""
OLD = "\n".join(("one", "two", "three", "four", "five", "six", "seven"))
NEW = "\n".join(("one", "2", "three", "four", "five", "6", "seven"))
START = 40  # the number of the first line: the block is a part of a longer file
MARKED = frozenset({41})
CONTEXTS = (3, 0, 1)  # lines kept around each change; 3 is the default
SIDE_WIDTH = 36  # the column with the context options and the toml block


class State(Model):
    context: int = CONTEXTS[0]


def set_context(s: State, label: str) -> State:
    return s.set(context=int(label))


update = Update()


@update.key("c", help="context")
def next_context(s: State) -> State:
    return s.set(context=CONTEXTS[(CONTEXTS.index(s.context) + 1) % len(CONTEXTS)])


def view(s: State):
    with Col(gap=1):
        with Row(gap=1):
            with Panel(title="python", subtitle="start=40, highlight_lines={41}, copy=True", grow=1):
                yield Code(PYTHON, "python", start=START, highlight_lines=MARKED, copy=True)
            with Panel(title="json", subtitle="line_numbers=False", width=SIDE_WIDTH):
                yield Code(JSON, "json", line_numbers=False)
        with Row(gap=1):
            with Panel(title=f"Diff(old, new, context={s.context})", grow=1):
                yield Diff(OLD, NEW, context=s.context)
            with Col(width=SIDE_WIDTH):
                with Panel(title="context (c)"):
                    yield RadioGroup(tuple(str(n) for n in sorted(CONTEXTS)), str(s.context), on_change=set_context)
                with Panel(title="toml"):
                    yield Code(TOML, "toml")
        yield Text("the ⧉ at the top right of the python block copies it: no handler needed", style="$muted")


PAGE = Page("Code", "Data", "Code by language, numbers from any line, marked lines, a copy button; Diff context",
            view, '''
Code(source, "python", start=40, highlight_lines={41}, copy=True)   # ⧉ copies it
Code(text, "json", line_numbers=False)      Code(text, "toml")      # None: plain text
Diff(old, new)                      # three lines around each change
Diff(old, new, context=0)           # only the changed lines
''', State(), update)
