"""The agent skill (`skills/tuitela`): its code runs, and every name it mentions exists."""

import re
from pathlib import Path
from typing import Any

import pytest

import tuitela
import tuitela.widget
from tuitela import App, Field, Model, Panel, fx
from tuitela.testing import Tester

SKILL = Path(__file__).parents[2] / "skills" / "tuitela"
LAYOUTS = SKILL / "references" / "layouts.md"
PAGES = (SKILL / "SKILL.md", SKILL / "references" / "choosing.md", LAYOUTS)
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


class Screen(Model):
    pane: int = 0
    draft: Field = Field()


PARTS = {  # the arguments of each layout; the last one of the panes is hidden on a narrow screen
    "sidebar": (("places", "page"), {}),
    "list_and_detail": (("items", "detail"), {}),
    "workbench": (("files", "editor", "terminal"), {}),
    "chat": (("messages", "context"), {}),
    "board": ((), {"todo": "todo", "done": "done"}),
    "one_column": (("content",), {}),
}


@pytest.mark.parametrize("width", [60, 120])
@pytest.mark.parametrize("name", [*PARTS, "dashboard"])
def test_the_layouts_of_the_skill_draw_wide_and_narrow(name, width):
    space: dict[str, Any] = {"__name__": "layouts"}
    exec("\n".join(re.findall(r"```python\n(.*?)```", LAYOUTS.read_text(encoding="utf-8"), re.DOTALL)), space)  # noqa: S102

    def view(m: Screen):
        if name == "dashboard":
            return space[name](m, [Panel("tile")] * 3, [Panel("chart")] * 2)
        parts, columns = PARTS[name]
        return space[name](m, *(Panel(f"the {part}") for part in parts),
                           **{key: Panel(f"the {text}") for key, text in columns.items()})

    t = Tester(App(Screen(), view), (width, 24))
    assert "help" in t.screen().splitlines()[-1]
    if name == "dashboard":
        assert t.screen().count("tile") == 3 and t.screen().count("chart") == 2
        return
    parts = (*PARTS[name][0], *PARTS[name][1])
    seen = sum(f"the {part}" in t.screen() for part in parts)
    assert seen == (len(parts) if width >= space["SIDE_BY_SIDE"] else 1)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_name_in_the_skill_exists(page):
    text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.DOTALL)
    spans = [re.sub(r'"[^"]*"', "", span) for span in CODE.findall(text)]
    names = {name for span in spans for name in NAME.findall(span)}
    known = {*tuitela.__all__, *dir(tuitela.widget), "Tester", "Name", "True"}
    assert names
    assert names - known == set()
    assert {name for span in spans for name in EFFECT.findall(span)} - set(dir(fx)) == set()
