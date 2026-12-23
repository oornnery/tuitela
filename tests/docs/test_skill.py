"""The agent skill (`skills/tuitela`): its code runs, and every name it mentions exists."""

import re
from pathlib import Path
from typing import Any

import pytest

import tuitela
import tuitela.widget
from tuitela import fx

SKILL = Path(__file__).parents[2] / "skills" / "tuitela"
PAGES = (SKILL / "SKILL.md", SKILL / "references" / "choosing.md")
CODE = re.compile(r"`([^`\n]+)`")
NAME = re.compile(r"(?<![\w.$/-])([A-Z][a-z]\w+)\b")
EFFECT = re.compile(r"\bfx\.(\w+)")


def test_the_code_of_the_skill_runs():
    blocks = re.findall(r"```python\n(.*?)```", PAGES[0].read_text(encoding="utf-8"), re.DOTALL)
    assert len(blocks) == 2
    space: dict[str, Any] = {"__name__": "skill"}
    for block in blocks:
        exec(block, space)  # noqa: S102 (our own text)
    assert space["t"].model.notes.items


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_name_in_the_skill_exists(page):
    text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.DOTALL)
    spans = [re.sub(r'"[^"]*"', "", span) for span in CODE.findall(text)]
    names = {name for span in spans for name in NAME.findall(span)}
    known = {*tuitela.__all__, *dir(tuitela.widget), "Tester", "Name", "True"}
    assert names
    assert names - known == set()
    assert {name for span in spans for name in EFFECT.findall(span)} - set(dir(fx)) == set()
