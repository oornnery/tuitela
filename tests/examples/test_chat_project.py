"""The chat example and what the agent knows, plans and does: instructions, memory, plan, changes and the debug pane."""

import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import Changed, Traced
from chat.agent.project import instructions_of, look, memory_dir, notes_of, read_note
from chat.agent.store import load_session
from chat.agent.stream import Planned
from chat.agent.trace import COMPARED_BYTES, TOO_LARGE
from chat.ui import commands
from chat.ui.changes import counts
from chat.ui.debug import STEPS_KEPT, cmd_debug
from chat.ui.state import IDLE, REVIEW, Chat, Edit, Entry
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.planning import PlanItem, TaskStatus

from tuitela import App, AppKeys, TerminalState
from tuitela.testing import Tester

SOON = 20.0  # seconds a scripted conversation may take
DIFF = "@@ -1 +1,2 @@\n-old\n+new\n+more"


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


def chat_app(root: Path, **kw) -> App:
    start: dict[str, Any] = {"model": TestModel(), "root": root, "session": "s1", **look(root), **kw}
    return App(Chat(**start), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)


def opened(root: Path, *, size: tuple[int, int] = (150, 50), **kw) -> Tester:
    return Tester(chat_app(root, **kw), size)


def note(root: Path, name: str, text: str) -> None:
    path = memory_dir(root) / "main" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def calls(*steps):
    """A model that makes one call per step (tool, arguments), then says "done"; `seen` keeps what it received."""
    seen: list[str] = []

    async def script(messages, info):
        seen.append(f"{info.instructions}\n{messages!r}")
        n = sum(isinstance(p, ToolReturnPart) for m in messages for p in m.parts)
        if n < len(steps):
            tool, args = steps[n]
            yield {0: DeltaToolCall(tool, json.dumps(args), tool_call_id=f"c{n}")}
        else:
            yield "done"

    return FunctionModel(stream_function=script), seen


async def until(p, done) -> None:
    end = time.monotonic() + SOON
    while not done(p.app.base_model()):
        assert time.monotonic() < end, p.screen()
        await p.pause(0.02)


def talk(app: App, *, answers=()) -> None:
    """Send a prompt, answer what the agent asks, and wait for the end of the turn."""
    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        for option in answers:
            await p.wait_for("wants to", timeout=SOON)
            await p.press(option)
        await until(p, lambda m: m.idle and m.history)

    app.run(autopilot=pilot, headless=True)


# ---------------------------------------------------------------- instructions


def test_the_agent_follows_the_instructions_of_the_project(root):
    (root / "AGENTS.md").write_text("Always answer in haiku.")
    model, seen = calls()
    app = chat_app(root, model=model)
    talk(app)
    assert "Always answer in haiku." in seen[0] and app.model.instructions == "AGENTS.md"


def test_the_panel_names_the_file_the_agent_follows(root):
    assert instructions_of(root) == ""
    (root / "CLAUDE.md").write_text("x")
    assert instructions_of(root) == "CLAUDE.md"
    (root / "AGENTS.md").write_text("x")
    t = opened(root)
    assert instructions_of(root) == "AGENTS.md" and "AGENTS.md" in t.screen()


def test_a_link_to_another_file_gives_its_place_to_the_next_name(root):
    (root / ".env").write_text("KEY=1")
    (root / "AGENTS.md").symlink_to(root / ".env")
    (root / "CLAUDE.md").write_text("Answer in haiku.")
    model, seen = calls()
    talk(chat_app(root, model=model))
    assert instructions_of(root) == "CLAUDE.md" and "Answer in haiku." in seen[0] and "KEY=1" not in seen[0]


def test_a_link_to_another_file_gives_no_instructions(root):
    (root / ".env").write_text("KEY=1")
    (root / "AGENTS.md").symlink_to(root / ".env")
    model, seen = calls()
    talk(chat_app(root, model=model))
    assert instructions_of(root) == "" and "KEY=1" not in seen[0]


# ---------------------------------------------------------------- memory


def test_a_note_is_kept_for_the_next_conversation_outside_the_project(root):
    save = ("write_memory", {"content": "the tests run with nox"})
    model, _ = calls(save)
    app = chat_app(root, model=model, mode="auto")
    talk(app)
    assert app.model.notes == ("MEMORY.md",) and "nox" in read_note(root, "MEMORY.md")
    assert list(root.iterdir()) == []
    model, seen = calls()
    talk(chat_app(root, model=model, session="s2"))
    assert "the tests run with nox" in seen[0]


def test_in_read_only_a_note_waits_for_your_answer(root):
    model, _ = calls(("write_memory", {"content": "secret plan"}))
    app = chat_app(root, model=model)
    talk(app, answers=("2",))
    assert app.model.notes == () and notes_of(root) == ()


def test_each_project_has_its_own_notes(root, tmp_path):
    note(root, "MEMORY.md", "of the first")
    other = tmp_path / "other" / "api"
    other.mkdir(parents=True)
    assert notes_of(root) == ("MEMORY.md",) and notes_of(other) == ()


def test_a_note_opens_from_the_panel_and_can_be_deleted(root):
    note(root, "MEMORY.md", "the tests run with nox")
    t = opened(root)
    t.click(("note", "MEMORY.md"))
    assert "the tests run with nox" in t.screen()
    t.press("right", "enter")
    assert "Delete MEMORY.md?" in t.screen() and notes_of(root)
    t.press("y")
    assert notes_of(root) == () and t.model.notes == ()


# ---------------------------------------------------------------- plan


def steps(*states: str) -> tuple[PlanItem, ...]:
    return tuple(PlanItem(id=str(i), content=f"step {i}", status=TaskStatus(s)) for i, s in enumerate(states))


def test_the_plan_of_the_agent_shows_in_the_panel_and_comes_back_with_the_session(root):
    plan = ("write_plan", {"items": [{"content": "read it", "status": "completed"},
                                     {"content": "fix it", "status": "in_progress"}]})
    model, _ = calls(plan)
    app = chat_app(root, model=model)

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.idle and getattr(load_session("s1")(), "plan", ()))  # a thread saves it

    app.run(autopilot=pilot, headless=True)
    assert [s.content for s in app.model.plan] == ["read it", "fix it"]
    t = opened(root, plan=app.model.plan)
    assert "▾ Plan" in t.screen() and "✓ read it" in t.screen() and "▸ fix it" in t.screen()
    t = opened(root, plan=app.model.plan, size=(80, 24))
    t.type("/plan").press("enter")
    assert "Plan 1/2" in t.screen() and "▸ fix it" in t.screen()


def test_the_next_answer_goes_on_with_the_same_plan(root):
    model, seen = calls()
    talk(chat_app(root, model=model, plan=steps("completed", "pending")))
    assert "step 1" in seen[0]


def test_a_plan_goes_to_the_conversation_of_its_agent(root):
    t = opened(root)
    t.send(Planned(99, steps("pending")))
    assert t.model.plan == ()


# ---------------------------------------------------------------- changes


def written(root: Path, path: str, content: str) -> Edit:
    model, _ = calls(("write_file", {"path": path, "content": content}))
    app = chat_app(root, model=model, mode="full")
    talk(app)
    return app.model.edits[-1]


def test_a_change_in_a_long_file_is_told_whole(root):
    lines = [f"line {i}" for i in range(5000)]
    (root / "long.txt").write_text("\n".join(lines))
    lines[2500] = "changed"
    edit = written(root, "long.txt", "\n".join(lines))
    assert counts(edit.diff) == (1, 1) and "+changed" in edit.diff
    assert counts(written(root, "long.txt", "\n".join("x" * 1500)).diff) == (1500, 5000)


def test_lines_that_look_like_the_header_of_a_diff_count(root):
    (root / "q.sql").write_text("-- drop me\nselect 1")
    assert counts(written(root, "q.sql", "++i;\nselect 1").diff) == (1, 1)


def test_a_new_file_and_one_too_large_are_listed_too(root):
    assert counts(written(root, "new.txt", "a\nb\n").diff) == (2, 0)
    edit = written(root, "big.txt", "x" * (COMPARED_BYTES + 1))
    t = opened(root, edits=(edit,))
    assert edit.diff == TOO_LARGE and "big.txt" in t.screen() and "changed" in t.screen()


def test_a_path_that_is_not_one_is_refused_and_the_turn_goes_on(root):
    model, _ = calls(("write_file", {"path": "a\0b", "content": "x"}))
    app = chat_app(root, model=model, mode="full")
    talk(app)
    assert app.model.edits == () and app.model.entries[-1].text == "done"


def test_the_files_the_assistant_read_are_in_the_panel(root):
    (root / "a.txt").write_text("x")
    model, _ = calls(("read_file", {"path": "a.txt"}))
    app = chat_app(root, model=model)
    talk(app)
    t = opened(root, entries=app.model.entries)
    t.click(("file", "a.txt"))
    assert t.model.bench_open


def test_looking_at_every_change_ends_the_review(root):
    (root / "api.py").write_text("new\nmore")
    t = opened(root, entries=(Entry("user", "go"),), history=("h",), edits=(Edit("api.py", DIFF),))
    assert t.model.status == REVIEW and "+2 -1" in t.screen()
    t.click(("change", "api.py"))
    assert "+more" in t.screen() and t.model.edits[0].seen and t.app.base_model().status == IDLE
    t.press("right", "enter")
    assert t.model.bench_open


def test_a_change_after_you_looked_asks_for_another_look(root):
    t = opened(root, entries=(Entry("user", "go"),), history=("h",), edits=(Edit("api.py", DIFF, seen=True),))
    t.send(Changed(t.model.run, "api.py", "+again"))
    assert not t.model.edits[0].seen


# ---------------------------------------------------------------- debug


def test_the_debug_pane_shows_each_request_answer_and_tool(root):
    (root / "a.txt").write_text("hello from the file")
    model, _ = calls(("read_file", {"path": "a.txt"}))
    app = chat_app(root, model=model)
    talk(app)
    trace = app.model.trace.items
    assert [s.kind for s in trace] == ["request", "answer", "tool", "request", "answer"]
    assert trace[2].title == "read_file" and "hello from the file" in trace[2].detail
    assert "[instructions]" in trace[0].detail and "[instructions]" not in trace[3].detail
    t = opened(root, trace=app.model.trace)
    assert "read_file" not in t.screen()
    t.press("f8")
    assert "debug" in t.screen() and "read_file" in t.screen()
    t.press("f8")
    assert "read_file" not in t.screen()


def test_the_debug_pane_says_what_you_answered_and_how_long_it_took(root):
    model, _ = calls(("write_file", {"path": "a.txt", "content": "x"}))
    app = chat_app(root, model=model)
    talk(app, answers=("1",))
    kinds = [s.kind for s in app.model.trace.items]
    assert (root / "a.txt").exists() and kinds.count("asked") == 1 and kinds.count("tool") == 1


def test_the_steps_of_a_subagent_carry_its_name(root):
    async def script(messages, _info):
        if messages[0].parts[-1].content == "SUBTASK":
            yield "THE REPORT"
        elif any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            yield "done"
        else:
            yield {0: DeltaToolCall("delegate_task", json.dumps({"agent_name": "explorer", "task": "SUBTASK"}),
                                    tool_call_id="c0")}

    app = chat_app(root, model=FunctionModel(stream_function=script))
    talk(app)
    assert [s.kind for s in app.model.trace.items if s.who == "explorer"] == ["request", "answer"]


@pytest.mark.parametrize("background", [False, True])
def test_a_subagent_that_fails_leaves_its_error_in_the_trace(root, background):
    async def script(messages, _info):
        if messages[0].parts[-1].content == "SUBTASK":
            raise RuntimeError("no such model")
        elif any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            yield "done"
        else:
            args = {"agent_name": "explorer", "task": "SUBTASK", "background": background}
            yield {0: DeltaToolCall("delegate_task", json.dumps(args), tool_call_id="c0")}

    app = chat_app(root, model=FunctionModel(stream_function=script))
    talk(app)
    errors = [s for s in app.model.trace.items if s.kind == "error"]
    assert [s.who for s in errors] == ["explorer"] and "no such model" in errors[0].detail


def test_a_state_folder_that_cannot_be_written_fails_the_turn_and_not_the_app(root, tmp_path, monkeypatch):
    (tmp_path / "taken").write_text("")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "taken"))
    app = chat_app(root)

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.failed)

    app.run(autopilot=pilot, headless=True)
    assert "NotADirectoryError" in app.model.entries[-1].text


def test_the_terminal_and_the_debug_pane_take_turns(root):
    t = opened(root, size=(80, 24), term=TerminalState(id="x"), term_open=True, debugging=True)
    assert "┌─ debug" not in t.screen()
    m = cmd_debug(t.model)
    assert m.debugging and not m.term_open


def test_a_model_that_fails_leaves_its_error_in_the_trace(root):
    async def broken(_messages, _info):
        raise RuntimeError("no such model")
        yield ""

    app = chat_app(root, model=FunctionModel(stream_function=broken))

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.failed)

    app.run(autopilot=pilot, headless=True)
    assert app.model.trace.items[-1].kind == "error" and "no such model" in app.model.trace.items[-1].detail


def test_the_trace_keeps_the_last_steps_and_follows_the_end_until_you_move(root):
    t = opened(root, debugging=True)
    for i in range(STEPS_KEPT + 5):
        t.send(Traced(t.model.run, "tool", f"call-{i}"))
    trace = t.model.trace
    assert len(trace) == STEPS_KEPT and trace.current.title == f"call-{STEPS_KEPT + 4}"
    marked = trace.to(10)
    t = opened(root, debugging=True, trace=marked)
    t.send(Traced(t.model.run, "tool", "newest"))
    assert t.model.trace.current is marked.current


def test_a_step_opens_with_its_full_text(root):
    t = opened(root, debugging=True)
    t.send(Traced(t.model.run, "tool", "read_file", '{"path": "a.txt"}\n\nthe whole result'))
    t.click(next(target for target, _ in t.app._last.regions if isinstance(target, tuple) and target[1:] == (0,)))
    assert "the whole result" in t.screen()


def test_the_context_moves_while_the_agent_works(root):
    t = opened(root)
    t.send(Traced(t.model.run, "answer", "x", context=1234))
    t.send(Traced(t.model.run, "answer", "x", context=9, who="explorer"))
    assert t.model.context == 1234


def test_a_cleared_conversation_forgets_its_plan_and_its_trace(root):
    t = opened(root, plan=steps("pending"), entries=(Entry("user", "go"),))
    t.send(Traced(t.model.run, "tool", "x"))
    m = commands.do_clear(t.model)
    assert m.plan == () and len(m.trace) == 0


