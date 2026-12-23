import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import build, models, store
from chat.agent.bridge import ALWAYS, NO, YES, Ask, Bridge
from chat.agent.stream import Compacted, Delta, Done, Failed, Thought, ToolCall, ToolResult, compact, failed_turn
from chat.ui import commands, intro, mentions
from chat.ui import view as chat_view
from chat.ui.state import Chat, Entry
from chat.ui.update import answer, update
from chat.ui.view import view
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.ask_user import AskUserRequest, Question, QuestionOption

from tuitela import App, AppKeys, Change, Field, Key, look
from tuitela.testing import Tester
from tuitela.widget import Copies


@pytest.fixture(autouse=True)
def no_disk_writes(tmp_path, monkeypatch):
    """No writing to the real ~/.local/state during the tests."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    # the header and the side panel show the folder and the branch: fix them so the screen does not depend
    # on where the tests run (a long folder name pushes text out of the header)
    monkeypatch.setattr(chat_view, "ROOT", Path("/work/project"))
    monkeypatch.setattr(chat_view, "BRANCH", "main")


def make_tester(**kw):
    app = App(Chat(**kw), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)
    return Tester(app, (100, 32))


def typed(*keys: str, **kw) -> Chat:
    """The chat after these keys, typed in the prompt (the field edits itself; update gets the rest)."""
    return make_tester(**kw).press(*keys).model


def send(m: Chat, text: str):
    """Sends `text` as the prompt; returns (model, stream)."""
    m, cmds = update(m.set(draft=Field(text)), Key("enter"))
    return m, cmds[0]


def drive(m: Chat, stream, answers=()):
    """Runs the stream; each agent request (Ask) is answered through update with the next answer."""
    answers = list(answers)
    asked = []

    async def go(m):
        async for msg in stream():
            r = update(m, msg)
            m = r[0] if isinstance(r, tuple) else r
            if isinstance(msg, Ask):
                asked.append(msg)
                m = answer(m, answers.pop(0), aid=m.asks[-1][0])
        return m

    return asyncio.run(go(m)), asked


def tool_entry(m: Chat) -> Entry:
    return next(e for e in m.entries if e.role == "tool")


# ---------------------------------------------------------------- agent with the harness


def test_reading_tools_run_without_asking():
    m, stream = send(Chat(model=TestModel(call_tools=["list_directory"])), "hi")
    t = make_tester()
    t.app.model = m
    assert "Thinking…" in t.resize(*t.size).screen()  # the spinner turns by itself while it answers
    m, asked = drive(m, stream)
    assert asked == [] and tool_entry(m).text == "list_directory"
    assert m.entries[-1].role == "assistant" and not m.busy and m.history


def test_command_asks_and_denial_reaches_the_model():
    m, stream = send(Chat(model=TestModel(call_tools=["run_command"])), "run it")
    m, asked = drive(m, stream, [NO])
    assert asked[0].title == "Run command?" and asked[0].options == (YES, ALWAYS, NO)
    assert "denied" in tool_entry(m).detail and m.asks == ()


def test_dont_ask_again_is_remembered_for_the_conversation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # TestModel writes to a file "a" in the workspace folder
    monkeypatch.setattr(build, "ROOT", tmp_path)
    m = Chat(model=TestModel(call_tools=["write_file"]))
    m, stream = send(m, "write")
    m, asked = drive(m, stream, [ALWAYS])
    assert len(asked) == 1 and m.remembered  # the harness stored the approval in our set
    m, stream = send(m, "again")
    m, asked = drive(m, stream, [])
    assert asked == []  # same file: does not ask again


def test_full_mode_never_asks_and_search_rule_asks():
    m, stream = send(Chat(model=TestModel(call_tools=["list_directory"]), mode="full"), "x")
    assert drive(m, stream)[1] == []
    m, stream = send(Chat(model=TestModel(call_tools=["duckduckgo_search"])), "search")
    m, asked = drive(m, stream, [NO])
    assert asked[0].title == "Allow tool?" and "duckduckgo_search" in asked[0].subject


def test_ask_user_question_becomes_a_choice_dialog():
    async def go():
        bridge = Bridge(run=1)
        request = AskUserRequest(questions=(Question(header="Color", question="Which color?", options=(
            QuestionOption(label="blue"), QuestionOption(label="green"))),), id="q1")
        task = asyncio.ensure_future(bridge.answer(request))
        msg = await bridge.queue.get()
        t = make_tester(run=1)
        t.send(msg)
        assert "The assistant asks:" in t.screen() and "Which color?" in t.screen() and "2. green" in t.screen()
        t.press("2")
        response = await task
        return response.answers[0].selected

    assert asyncio.run(go()) == ("green",)


def test_question_with_several_answers_becomes_a_checklist():
    async def go(*keys):
        bridge = Bridge(run=1)
        request = AskUserRequest(questions=(Question(header="Extras", question="Which extras?", multi_select=True,
                                                     options=(QuestionOption(label="docs", description="the site"),
                                                              QuestionOption(label="tests"),
                                                              QuestionOption(label="ci"))),), id="q1")
        task = asyncio.ensure_future(bridge.answer(request))
        t = make_tester(run=1)
        t.send(await bridge.queue.get())
        assert "Which extras?" in t.screen() and "the site" in t.screen()  # what the marked option means
        t.press("enter")  # nothing checked: it stays open
        assert "choose at least one" in t.screen()
        t.press(*keys)
        assert t.dialog is None and t.model.asks == ()
        return await task

    assert asyncio.run(go(" ", "down", "down", " ", "enter")).answers[0].selected == ("docs", "ci")
    assert asyncio.run(go(" ", "esc")).cancelled


@pytest.mark.parametrize("many", [False, True])
def test_the_longest_question_fits_a_small_terminal(many):
    options = tuple(QuestionOption(label=f"option {i}", description="word " * 39) for i in range(6))
    request = AskUserRequest(questions=(Question(header="Long", question="Which? " * 70 + "THE END", options=options,
                                                 multi_select=many),), id="q1")

    async def go():
        bridge = Bridge(run=1)
        task = asyncio.ensure_future(bridge.answer(request))
        t = make_tester(run=1).resize(80, 24)
        t.send(await bridge.queue.get())
        assert all(f"option {i}" in t.screen() for i in range(6)) and "cancel" in t.screen()
        assert t.focus == ("options",) and "THE END" not in t.screen()
        t.press("tab", "end")
        assert "THE END" in t.screen() and "option 5" in t.screen()
        t.press("esc")
        return await task

    assert asyncio.run(go()).cancelled


def test_each_result_goes_to_its_own_call():
    m = Chat(run=1, busy=True, entries=(Entry("user", "read both"),))
    for msg in (ToolCall(1, "read_file", '{"path":"a.py"}', "one"), ToolCall(1, "read_file", '{"path":"b.py"}', "two"),
                ToolResult(1, "text of a", "one"), ToolResult(1, "text of b", "two"), ToolResult(1, "lost", "three")):
        m = update(m, msg)
    assert [(e.detail.split("\n")[1], e.received) for e in m.entries[1:]] == [
        ("text of a", "text of a"), ("text of b", "text of b")]


def test_tool_arguments_read_as_text():
    assert chat_view.plain_args('{"path": "src/a.py"}') == "src/a.py"
    assert chat_view.plain_args('{"path": "a.py", "limit": 20}') == "path=a.py, limit=20"
    assert chat_view.plain_args("{}") == "" and chat_view.plain_args("not json") == "not json"
    long = chat_view.plain_args('{"content": "' + "word\\n" * 100 + '"}')
    assert len(long) == chat_view.ARG_CHARS + 1 and "\n" not in long


def test_a_command_is_never_cut():
    command = "echo " + "a" * 100 + " && rm -r build"
    call = json.dumps({"command": command, "cwd": "."})
    assert command in chat_view.plain_args(call)
    whole = chat_view.full_call(Entry("tool", "run_command", detail=f"{call}\nok", received="done"))
    assert command in whole and whole.endswith("done")


def test_a_resumed_conversation_keeps_the_full_tool_results():
    entry = {"role": "tool", "text": "read_file", "detail": "{}\n2 lines", "open": False, "received": "one\ntwo"}
    store.save_session("20261123-070000", "x/y", [entry], ())()
    assert update(Chat(), store.load_session("20261123-070000")()).entries[0].received == "one\ntwo"


def test_stale_ask_is_answered_with_none():
    loop = asyncio.new_event_loop()
    future = loop.create_future()
    m = update(Chat(run=2), Ask(1, "permission", "x", "y", "", ("Yes",), future=future))
    assert future.result() is None and m == Chat(run=2)
    loop.close()


# ---------------------------------------------------------------- commands and dialogs


def test_slash_menu_and_submenus():
    m = typed("/")
    assert [i.label for i in commands.menu_items(m)][:4] == ["/help", "/clear", "/new", "/resume"]
    m = typed(*"/permissions auto", "enter")
    assert m.mode == "auto" and m.draft.value == ""
    t = make_tester()
    t.press(*"/perm", "enter")  # a command with options and no argument opens a picker
    assert t.dialog is not None and "/permissions" in t.screen() and t.model.draft.value == ""
    t.press(*"full", "enter")
    assert t.model.mode == "full" and t.dialog is None
    t.press(*"/model", "enter", *"opus", "enter")
    assert t.model.model == "anthropic/claude-opus-5.6"
    m = typed(*"/model opus", "enter")
    assert m.model == "anthropic/claude-opus-5.6"
    m = typed(*"/xyz", "enter")
    assert "unknown command" in m.entries[-1].text
    assert typed("/", "c", "tab").draft.value == "/clear"  # tab completes: it does not move the focus
    assert typed("/", "esc").draft.value == ""


def test_help_theme_clear_and_exit_dialogs():
    t = make_tester(entries=(Entry("user", "hi"),))
    t.press("?")  # typed in the empty field: opens the help instead
    assert "Help" in t.screen() and "/permissions" in t.screen() and t.model.draft.value == ""
    t.press("esc")
    t.type("/theme").press("enter", "down")
    assert look.theme.name == "catppuccin-mocha"
    t.press("esc")
    assert look.theme.name == "tokyo-night"
    t.press("ctrl+l", "left", "enter")
    assert t.model.entries == ()
    assert "ctrl+t theme" in t.screen()
    t.press("ctrl+c")
    assert "Quit tuitela chat?" in t.screen() and "being written" not in t.screen()
    t.press("ctrl+c")
    assert not t.running


def test_ctrl_c_and_esc_interrupt_while_busy():
    class Token:
        cancelled = 0

        def cancel(self):
            self.cancelled += 1

    token = Token()
    update(Chat(busy=True, token=token), Key("ctrl+c"))
    update(Chat(busy=True, token=token), Key("esc"))
    assert token.cancelled == 2
    assert "The answer being written is lost" in commands.exit_question(Chat(busy=True))  # /exit while answering


def test_each_thinking_opens_on_its_own():
    m = Chat(run=1, busy=True, entries=(Entry("user", "a"),))
    for msg in (Thought(1, "musing 1"), Delta(1, "r1"), Thought(1, "musing 2"), Delta(1, "r2")):
        m = update(m, msg)
    t = make_tester()
    t.app.model = m.set(busy=False)
    t.resize(*t.size)
    assert "musing" not in t.screen() and "click to view" in t.screen()
    t.press("ctrl+o")
    assert "musing 2" in t.screen() and "musing 1" not in t.screen()
    t.click(("entry", 1))
    assert "musing 1" in t.screen()


def test_without_key_says_how_to_set_it_once_and_keeps_the_message():
    t = make_tester(api_key=None)
    assert "OPENROUTER_API_KEY" in t.screen()  # on the welcome card, before the first message
    m = t.press("x", "enter", "enter").model
    assert [e.role for e in m.entries] == ["error"] and "OPENROUTER_API_KEY" in m.entries[0].text
    assert m.draft.value == "x"
    assert "OPENROUTER_API_KEY" not in make_tester(api_key="k").screen()


# ---------------------------------------------------------------- @, history, models


def test_mentions_attach_files_but_never_secrets(tmp_path, monkeypatch):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print(1)\nprint(2)\n")
    (tmp_path / ".env").write_text("SECRET=1")
    (tmp_path / "key.pem").write_text("x")
    monkeypatch.setattr(mentions, "ROOT", tmp_path)
    mentions.refresh_files()
    try:
        t = make_tester().press(*"see @ap")
        assert [i.label for i in commands.menu_items(t.model)] == ["@src/app.py"]
        assert t.press("enter").model.draft.value == "see @src/app.py "
        full, read = mentions.attach_files("@src/app.py @.env @key.pem @../outside @nothing")
        assert read == [("src/app.py", 2)] and "SECRET" not in full
        m = typed(*"@ap", "esc")
        assert m.draft.value == "@ap" and commands.menu_items(m) == []  # esc only closes the popup
    finally:
        mentions.refresh_files()


def test_prompt_history_and_sessions():
    t = make_tester(prompts=("first", "second")).press("up", "up")
    assert t.model.draft.value == "first"
    assert t.press("down", "down").model.draft.value == ""
    assert typed("a", "up", prompts=("x",)).draft.value == "a"

    from pydantic_ai.messages import ModelRequest, UserPromptPart

    store.save_session("20261123-100000", "x/y", [{"role": "user", "text": "hi", "detail": "", "open": False}],
                       (ModelRequest(parts=[UserPromptPart("hi")]),))()
    assert store.list_sessions() == [("20261123-100000", "hi")]
    t = make_tester()
    t.type("/resume").press("enter")
    assert "Resume conversation" in t.screen()
    t.send(store.load_session("20261123-100000")())
    assert t.model.entries[0].text == "hi" and len(t.model.history) == 1
    assert isinstance(store.load_session("../../etc/passwd")(), store.SessionFailed)


def test_model_list_from_api_is_validated():
    good = {"id": "x/y", "context_length": 200000, "supported_parameters": ["tools"],
            "pricing": {"prompt": "0.000002", "completion": "0.00001"}}
    assert models._model_entry(good) == ("x/y", "200k · $2/$10 per 1M")
    assert models._model_entry({**good, "supported_parameters": []}) is None
    assert models._model_entry("junk") is None
    m = update(Chat(), models.ModelsLoaded((("a/one", "1k"), ("b/two", "2k"))))
    assert [i.value for i in commands.menu_items(m.set(draft=Field("/model tw")))] == ["b/two"]


def test_view_renders_every_entry_kind():
    entries = (Entry("user", "hi @a.py"), Entry("read", "a.py", "3 lines"), Entry("thinking", "hm"),
               Entry("tool", "run_command", '{"command":"ls"}\n2 lines'), Entry("assistant", "**hello**"),
               Entry("info", "note"), Entry("error", "failed"))
    out = make_tester(entries=entries).screen()
    for piece in ("> hi @a.py", "Read a.py", "Thinking", "run_command", "└ 2 lines", "hello", "note", "failed"):
        assert piece in out, piece


def test_agent_package_never_imports_tela():
    """agent/ is only Pydantic AI + harness; the interface lives in ui/."""
    folder = Path(__file__).parents[2] / "examples" / "chat" / "agent"
    for path in folder.glob("*.py"):
        code = path.read_text()
        assert "from tuitela" not in code and "import tuitela" not in code and "from ..ui" not in code, path.name


def test_settings_hide_parts_change_mode_and_are_saved():
    t = make_tester()
    entries = (Entry("thinking", "hmm"), Entry("tool", "lookup", "a.py"),
               Entry("assistant", "| a | b |\n|---|---|\n| 1 | 2 |"))
    t.app.model = t.model.set(entries=entries)
    t.press("f2")
    assert "Settings" in t.screen() and "Side panel" in t.screen()
    t.press("down", " ", "down", " ", "esc")  # turns off Thinking and Tools
    assert not t.model.prefs.thinking and not t.model.prefs.tools
    screen = t.screen()
    assert "click to view" not in screen and "lookup(" not in screen and "│ b" in screen and "|---|" not in screen
    _, save = commands.setting_changed(t.model, Change("compact", True))  # the Tester runs no cmds: run it here
    save()
    assert store.load_prefs() == {"markdown": True, "thinking": False, "tools": False, "header": True,
                                  "sidebar": True, "intro": True, "compact": True}
    assert "● read-only" in screen and "thinking low" in screen and "▾ Files" in screen
    t.press("shift+tab")
    assert t.model.mode == "auto" and t.screen().count("● auto") == 1  # only in the header
    t.press("ctrl+b")
    assert not t.model.prefs.sidebar and "▾ Files" not in t.screen() and "● auto" in t.screen()
    t.press("f2", *["down"] * 3, " ", "esc")  # turns off the header
    assert "● auto" not in t.screen() and "permissions: auto" in t.screen()
    t.press(*"/settings", "enter")
    assert "Settings" in t.screen()


def test_compact_glues_agent_steps_but_keeps_turns_apart():
    entries = (Entry("assistant", "first reply"), Entry("user", "my question"), Entry("tool", "lookup", "x"),
               Entry("tool", "lookup", "y"), Entry("assistant", "second reply"))
    t = make_tester(entries=entries)
    t.app.model = t.model.set(prefs=t.model.prefs.set(compact=True))
    lines = [line.split("  ╭")[0].split("  │")[0].rstrip() for line in t.resize(*t.size).screen().split("\n")]
    at = {name: next(i for i, line in enumerate(lines) if name in line)
          for name in ("first reply", "my question", "lookup(x)", "lookup(y)", "second reply")}
    assert at["my question"] - at["first reply"] == 2
    assert at["lookup(x)"] - at["my question"] == 2
    assert at["lookup(y)"] - at["lookup(x)"] == 1 and at["second reply"] - at["lookup(y)"] == 2


def test_side_panel_shows_context_cost_and_collapses_sections():
    limits = {"x/y": (200_000, 1e-6, 5e-6)}
    assert models._model_limits({"context_length": 200_000, "pricing": {"prompt": "0.000001", "completion": "5e-6"}}) \
        == limits["x/y"]
    assert models._model_limits({"pricing": "junk"}) == (0, 0.0, 0.0)
    m = update(Chat(model="x/y", api_key="k"), models.ModelsLoaded((("x/y", "200k"),), limits))
    m = update(m.set(entries=(Entry("user", "first question"), Entry("read", "README.md", "9 lines")), run=1),
               Done(1, (), (10_000, 2_000), 50_000))[0]
    assert m.context == 50_000 and m.cost == pytest.approx(0.02)
    t = make_tester()
    t.app.model = m
    screen = t.resize(*t.size).screen()
    assert "first question" in screen and "25% used" in screen and "50K / 200K" in screen
    assert "spent $0.02" in screen and "README.md" in screen and "branch" in screen
    t.click(("side", "Files"))
    assert "▸ Files  1" in t.screen() and t.model.closed == {"Files"}
    t.click(("side", "Files"))
    assert "▾ Files" in t.screen()
    assert commands.do_clear(t.model).context == 0 and commands.do_clear(t.model).cost == 0


def test_rename_by_click_and_by_command_is_saved_with_the_session():
    t = make_tester(entries=(Entry("user", "first question"),), session="20261123-101010")
    screen = t.screen()
    assert "first question" in screen and "✎" in screen and "▾ Environment" not in screen and "branch" in screen
    t.click("title")
    assert "Rename" in t.screen()
    t.press("ctrl+a", *"Palmeiras match", "enter")
    assert t.model.title == "Palmeiras match" and "Palmeiras match" in t.screen()
    t.press(*"/rename Another name", "enter")
    assert t.model.title == "Another name" and t.model.name == "Another name"
    store.save_session(t.model.session, "x/y", [], (), t.model.title)()
    assert store.list_sessions() == [("20261123-101010", "Another name")]
    loaded = store.load_session("20261123-101010")()
    assert update(t.model.set(title=""), loaded).title == "Another name"
    assert commands.do_clear(t.model).name == "New conversation"


def test_intro_plays_then_opens_the_chat_and_any_key_skips_it():
    t = make_tester(intro=True)
    assert "press any key to skip" in t.screen() and t.focus is None  # the logo plays by itself
    t.press("x")
    assert not t.model.playing_intro and "Welcome" in t.screen() and t.model.draft.value == ""
    assert intro.end_intro(Chat(intro=True)).intro is False  # what the Logo's on_done calls once it was read
    off = make_tester(intro=True)
    off.app.model = off.model.set(prefs=off.model.prefs.set(intro=False))
    assert "Welcome" in off.resize(*off.size).screen()


def test_raw_view_shows_content_as_received_for_answers_and_tools():
    m = Chat(run=1, entries=(Entry("user", "hi"),), busy=True)
    m = update(m, ToolCall(1, "read_file", '{"path":"a.py"}'))
    m = update(m, ToolResult(1, "line one\nline two\nline three"))
    m = update(m, Delta(1, "**bold** answer"))
    t = make_tester()
    t.app.model = m.set(busy=False)
    assert "**bold**" not in t.resize(*t.size).screen() and "line two" not in t.screen()
    t.press("ctrl+r")
    assert "**bold** answer" in t.screen() and "raw ·" in t.screen()
    t.press("ctrl+r").click(("raw", 1))
    assert "**bold**" not in t.screen() and "line two" in t.screen()


def test_compact_replaces_history_with_a_summary():
    m = Chat(model=TestModel(custom_output_text="- user said hi"), history=("old",) * 0)
    assert "nothing to compact" in commands.cmd_compact(m).entries[-1].text
    m = m.set(history=(ModelRequest(parts=[UserPromptPart(content="hello")]),
                       ModelResponse(parts=[TextPart(content="hi")])))
    busy, cmd = commands.cmd_compact(m.set(context=5_000))
    assert busy.busy and busy.run == m.run + 1
    msg = asyncio.run(cmd())
    assert isinstance(msg, Compacted) and msg.summary == "- user said hi" and len(msg.history) == 2
    done = update(busy, msg)[0]
    assert not done.busy and done.history == msg.history and "compacted: 5,000" in done.entries[-1].text
    assert update(busy, Compacted(0, "old run", (), (0, 0))) == busy  # an answer from a stopped run is ignored
    stopped = update(busy, Key("esc"))
    assert not stopped.busy and stopped.run == busy.run + 1
    failed = asyncio.run(compact(TestModel(custom_output_text="x"), ("not a message",), 9)())
    assert type(failed).__name__ == "Failed" and failed.run == 9


def test_slash_and_mention_use_the_autocomplete_dropdown_and_rows_are_clickable(tmp_path, monkeypatch):
    (tmp_path / "notes.md").write_text("x")
    monkeypatch.setattr(mentions, "ROOT", tmp_path)
    mentions.refresh_files()
    t = make_tester()
    t.type("/re")
    lines = t.screen().split("\n")
    names = next(i for i, line in enumerate(lines) if "/resume" in line and "/rename" in line)  # one row of names
    prompt = next(i for i, line in enumerate(lines) if "> /re" in line)
    assert names < prompt and any("resume a saved conversation" in line for line in lines[:names])  # help on top
    t.click(("menu", 1))  # /rename has no options: clicking runs it
    assert "Rename" in t.screen()
    t.press("esc").type("see @no")
    assert "@notes.md" in t.screen()
    t.click(("menu", 0))
    assert t.model.draft.value == "see @notes.md "


def test_answer_actions_are_visible_with_tooltips_and_copy_works():
    t = make_tester(entries=(Entry("user", "hi"), Entry("assistant", "**bold** answer")))
    screen = t.screen()
    assert "≡" in screen and "⧉" in screen and "click to view raw" not in screen
    t.hover(("raw", 1))
    assert "click to view raw (ctrl+r)" in t.screen()
    t.click(("raw", 1)).hover("title")  # move away: the tooltip sits over the first line of the box
    assert "**bold** answer" in t.screen() and "raw ·" in t.screen()
    t.click(Copies("**bold** answer", "answer copied to the clipboard", "click to copy this answer"))
    assert t.app.copied == "**bold** answer" and "copied" in t.toasts[-1]
    t.hover("mode")
    assert "click or shift+tab to switch" in t.screen()
    t.click("mode")
    assert t.model.mode == "auto"
    t.hover("title")
    assert "click to rename" in t.screen()


def test_resume_restores_usage_and_estimates_context_for_old_sessions():
    history = (ModelRequest(parts=[UserPromptPart(content="hello " * 400)]),)
    store.save_session("20261123-090000", "x/y", [], history, "named",
                       {"tokens": [1200, 300], "context": 900, "cost": 0.5})()
    m = update(Chat(), store.load_session("20261123-090000")())
    assert (m.tokens, m.context, m.cost, m.title) == ((1200, 300), 900, 0.5, "named")
    store.save_session("20261123-080000", "x/y", [], history)()  # no usage saved, like older files
    old = update(Chat(), store.load_session("20261123-080000")())
    assert old.tokens == (0, 0) and 500 < old.context < 1000  # about 2400 characters of history
    done = update(old.set(context=0, busy=True, run=1), Compacted(1, "s", (), (2000, 100)))[0]
    assert "compacted: 2,000" in done.entries[-1].text


def test_failed_search_goes_back_to_the_model_and_failed_turns_stay_in_history(monkeypatch):
    tool = build.search_tool()

    async def broken(query):
        raise RuntimeError("No results found.")

    monkeypatch.setattr(build, "duckduckgo_search_tool", lambda **kw: type("T", (), {"function": staticmethod(broken),
                                                                                      "description": "search"})())
    answer = asyncio.run(build.search_tool().function("holidays"))
    assert "search failed (RuntimeError: No results found.)" in answer and tool.name == "duckduckgo_search"
    history = failed_turn((), "next holiday?", "Boom: it broke")
    assert len(history) == 2 and "Boom: it broke" in history[1].parts[0].content
    m = update(Chat(run=1, busy=True, session="s"), Failed(1, "Boom: it broke", history))[0]
    assert m.history == history and not m.busy and m.entries[-1].role == "error"


def test_terminal_pane_opens_takes_the_keys_and_closes_when_the_shell_ends():
    t = make_tester().press("f3")
    assert t.model.term_open and t.model.term.cwd == str(build.ROOT) and t.focus == ("term",)
    assert "f3 back to the chat" in t.screen()
    t.press("x")
    assert t.model.draft.value == ""  # keys belong to the pane, not to the prompt behind it
    term = t.model.term
    t.press("f3")
    assert not t.model.term_open and t.model.term is term and t.focus == ("draft",)  # hidden, the shell runs on
    assert t.press("x").model.draft.value == "x"
    closed, _ = commands.terminal_closed(t.model.set(term_open=True), 0)
    assert closed.term is None and not closed.term_open and "terminal closed (status 0)" in closed.entries[-1].text
    t = make_tester()
    t.press(*"/terminal", "enter")
    assert t.model.term_open
