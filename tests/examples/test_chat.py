import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import build, models, store
from chat.agent.bridge import ALWAYS, NO, YES, Ask, Bridge
from chat.agent.stream import Delta, Done, Thought
from chat.ui import commands, mentions
from chat.ui.state import Chat, Entry, Tick
from chat.ui.update import subscriptions, update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.ask_user import AskUserRequest, Question, QuestionOption

from tela import App, Changed, Key, Picked
from tela.testing import Tester, press


@pytest.fixture(autouse=True)
def no_disk_writes(tmp_path, monkeypatch):
    """Nada de escrever no ~/.local/state de verdade durante os testes."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


def make_tester(**kw):
    return Tester(App(Chat(**kw), update, view, subscriptions=subscriptions, quit_on_ctrl_c=False), (100, 32))


def send(m: Chat, text: str):
    """Digita e envia; devolve (model, stream)."""
    m, cmds = update(press(update, m, *text), Key("enter"))
    return m, cmds[0]


def drive(m: Chat, stream, answers=()):
    """Roda o stream; cada pedido do agente (Ask) é respondido pelo update com a próxima resposta."""
    answers = list(answers)
    asked = []

    async def go(m):
        async for msg in stream():
            r = update(m, msg)
            m = r[0] if isinstance(r, tuple) else r
            if isinstance(msg, Ask):
                asked.append(msg)
                m = update(m, Picked(("ask", m.asks[-1][0]), answers.pop(0)))
        return m

    return asyncio.run(go(m)), asked


def tool_entry(m: Chat) -> Entry:
    return next(e for e in m.entries if e.role == "tool")


# ---------------------------------------------------------------- agente com o harness


def test_reading_tools_run_without_asking():
    m, stream = send(Chat(model=TestModel(call_tools=["list_directory"])), "oi")
    assert m.busy and subscriptions(m)  # spinner liga enquanto responde
    m, asked = drive(m, stream)
    assert asked == [] and tool_entry(m).text == "list_directory"
    assert m.entries[-1].role == "assistant" and not m.busy and m.history and not subscriptions(m)


def test_command_asks_and_denial_reaches_the_model():
    m, stream = send(Chat(model=TestModel(call_tools=["run_command"])), "rode")
    m, asked = drive(m, stream, [NO])
    assert asked[0].title == "Run command?" and asked[0].options == (YES, ALWAYS, NO)
    assert "denied" in tool_entry(m).detail and m.asks == ()


def test_dont_ask_again_is_remembered_for_the_conversation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # o TestModel escreve num arquivo "a" na pasta do workspace
    monkeypatch.setattr(build, "ROOT", tmp_path)
    m = Chat(model=TestModel(call_tools=["write_file"]))
    m, stream = send(m, "escreva")
    m, asked = drive(m, stream, [ALWAYS])
    assert len(asked) == 1 and m.remembered  # o harness guardou a liberação no nosso conjunto
    m, stream = send(m, "de novo")
    m, asked = drive(m, stream, [])
    assert asked == []  # mesmo arquivo: não pergunta de novo


def test_full_mode_never_asks_and_search_rule_asks():
    m, stream = send(Chat(model=TestModel(call_tools=["list_directory"]), mode="full"), "x")
    assert drive(m, stream)[1] == []
    m, stream = send(Chat(model=TestModel(call_tools=["duckduckgo_search"])), "busque")
    m, asked = drive(m, stream, [NO])
    assert asked[0].title == "Allow tool?" and "duckduckgo_search" in asked[0].subject


def test_ask_user_question_becomes_a_choice_dialog():
    async def go():
        bridge = Bridge(run=1)
        request = AskUserRequest(questions=(Question(header="Cor", question="Qual cor?", options=(
            QuestionOption(label="azul"), QuestionOption(label="verde"))),), id="q1")
        task = asyncio.ensure_future(bridge.answer(request))
        msg = await bridge.queue.get()
        t = make_tester(run=1)
        t.send(msg)
        assert "The assistant asks:" in t.screen() and "Qual cor?" in t.screen() and "2. verde" in t.screen()
        t.press("2")
        response = await task
        return response.answers[0].selected

    assert asyncio.run(go()) == ("verde",)


def test_stale_ask_is_answered_with_none():
    loop = asyncio.new_event_loop()
    future = loop.create_future()
    m = update(Chat(run=2), Ask(1, "permission", "x", "y", "", ("Sim",), future=future))
    assert future.result() is None and m == Chat(run=2)
    loop.close()


# ---------------------------------------------------------------- comandos e diálogos


def test_slash_menu_and_submenus():
    m = press(update, Chat(), "/")
    assert [i.label for i in commands.menu_items(m)][:4] == ["/help", "/clear", "/new", "/resume"]
    m = press(update, Chat(), *"/perm", "enter")
    assert m.draft.value == "/permissions "
    m = press(update, m, *"auto", "enter")
    assert m.mode == "auto" and m.draft.value == ""
    m = press(update, Chat(), *"/model opus", "enter")
    assert m.model == "anthropic/claude-opus-5.5"
    m = press(update, Chat(), *"/xyz", "enter")
    assert "unknown command" in m.entries[-1].text
    assert press(update, Chat(), "/", "c", "tab").draft.value == "/clear"
    assert press(update, Chat(), "/", "esc").draft.value == ""


def test_help_theme_clear_and_exit_dialogs():
    t = make_tester(entries=(Entry("user", "oi"),))
    t.press("?")
    assert "Help" in t.screen() and "/permissions" in t.screen()
    t.press("esc")
    t.type("/theme").press("enter", "down")
    assert t.app.theme.name == "catppuccin-mocha"
    t.press("esc")
    assert t.app.theme.name == "tokyo-night"
    t.press("ctrl+l", "left", "enter")
    assert t.model.entries == ()
    t.press("ctrl+c")
    assert "Quit tela chat?" in t.screen()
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


def test_each_thinking_opens_on_its_own():
    m = Chat(run=1, busy=True, entries=(Entry("user", "a"),))
    for msg in (Thought(1, "passo 1"), Delta(1, "r1"), Thought(1, "passo 2"), Delta(1, "r2")):
        m = update(m, msg)
    t = make_tester()
    t.app.model = m.set(busy=False)
    t.send(Tick())
    assert "passo" not in t.screen() and "click to view" in t.screen()
    t.press("ctrl+o")
    assert "passo 2" in t.screen() and "passo 1" not in t.screen()
    t.click(("entry", 1))
    assert "passo 1" in t.screen()


def test_without_key_shows_error():
    m = press(update, Chat(api_key=None), "x", "enter")
    assert m.entries[-1].role == "error" and "OPENROUTER_API_KEY" in m.entries[-1].text


# ---------------------------------------------------------------- @, histórico, modelos


def test_mentions_attach_files_but_never_secrets(tmp_path, monkeypatch):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print(1)\nprint(2)\n")
    (tmp_path / ".env").write_text("SEGREDO=1")
    (tmp_path / "chave.pem").write_text("x")
    monkeypatch.setattr(mentions, "ROOT", tmp_path)
    mentions.refresh_files()
    try:
        m = press(update, Chat(), *"veja @ap")
        assert [i.label for i in commands.menu_items(m)] == ["@src/app.py"]
        assert press(update, m, "enter").draft.value == "veja @src/app.py "
        full, read = mentions.attach_files("@src/app.py @.env @chave.pem @../fora @nada")
        assert read == [("src/app.py", 3)] and "SEGREDO" not in full
        m = press(update, Chat(), *"@ap", "esc")
        assert m.draft.value == "@ap" and commands.menu_items(m) == []  # esc só fecha o popup
    finally:
        mentions.refresh_files()


def test_prompt_history_and_sessions():
    m = press(update, Chat(prompts=("primeiro", "segundo")), "up", "up")
    assert m.draft.value == "primeiro"
    assert press(update, m, "down", "down").draft.value == ""
    assert press(update, Chat(prompts=("x",)), "a", "up").draft.value == "a"

    from pydantic_ai.messages import ModelRequest, UserPromptPart

    store.save_session("20261123-100000", "x/y", [{"role": "user", "text": "oi", "detail": "", "open": False}],
                       (ModelRequest(parts=[UserPromptPart("oi")]),))()
    assert store.list_sessions() == [("20261123-100000", "oi")]
    t = make_tester()
    t.type("/resume").press("enter")
    assert "Resume conversation" in t.screen()
    t.send(store.load_session("20261123-100000")())
    assert t.model.entries[0].text == "oi" and len(t.model.history) == 1
    assert isinstance(store.load_session("../../etc/passwd")(), store.SessionFailed)


def test_model_list_from_api_is_validated():
    good = {"id": "x/y", "context_length": 200000, "supported_parameters": ["tools"],
            "pricing": {"prompt": "0.000002", "completion": "0.00001"}}
    assert models._model_entry(good) == ("x/y", "200k · $2/$10 per 1M")
    assert models._model_entry({**good, "supported_parameters": []}) is None
    assert models._model_entry("lixo") is None
    m = update(Chat(), models.ModelsLoaded((("a/um", "1k"), ("b/dois", "2k"))))
    assert [i.value for i in commands.menu_items(press(update, m, *"/model do"))] == ["b/dois"]


def test_view_renders_every_entry_kind():
    entries = (Entry("user", "oi @a.py"), Entry("read", "a.py", "3 linhas"), Entry("thinking", "hm"),
               Entry("tool", "run_command", '{"command":"ls"}\n2 linhas'), Entry("assistant", "**olá**"),
               Entry("info", "nota"), Entry("error", "falhou"))
    out = make_tester(entries=entries).screen()
    for piece in ("> oi @a.py", "Read a.py", "Thinking", "run_command", "└ 2 linhas", "olá", "nota", "falhou"):
        assert piece in out, piece


def test_agent_package_never_imports_tela():
    """agent/ é só Pydantic AI + harness; a interface fica em ui/."""
    folder = Path(__file__).parents[2] / "examples" / "chat" / "agent"
    for path in folder.glob("*.py"):
        code = path.read_text()
        assert "from tela" not in code and "import tela" not in code and "from ..ui" not in code, path.name


def test_settings_hide_parts_change_mode_and_are_saved():
    t = make_tester()
    entries = (Entry("thinking", "hum"), Entry("tool", "ler", "a.py"),
               Entry("assistant", "| a | b |\n|---|---|\n| 1 | 2 |"))
    t.app.model = t.model.set(entries=entries)
    t.press("f2")
    assert "Settings" in t.screen() and "Side panel" in t.screen()
    t.press("down", " ", "down", " ", "esc")  # desliga Pensamento e Ferramentas
    assert not t.model.prefs.thinking and not t.model.prefs.tools
    screen = t.screen()
    assert "click to view" not in screen and "ler(" not in screen and "│ b" in screen and "|---|" not in screen
    _, save = update(t.model, Changed("settings", "compact", True))  # o Tester não roda cmds: roda aqui
    save()
    assert store.load_prefs() == {"markdown": True, "thinking": False, "tools": False, "header": True,
                                  "sidebar": True, "compact": True}
    assert "● read-only" in screen and "thinking low" in screen and "▾ Files" in screen
    t.press("shift+tab")
    assert t.model.mode == "auto" and t.screen().count("● auto") == 1  # só no cabeçalho
    t.press("ctrl+b")
    assert not t.model.prefs.sidebar and "▾ Files" not in t.screen() and "● auto" in t.screen()
    t.press("f2", *["down"] * 3, " ", "esc")  # desliga o cabeçalho
    assert "● auto" not in t.screen() and "permissions: auto" in t.screen()
    t.press(*"/settings", "enter")
    assert "Settings" in t.screen()


def test_compact_glues_agent_steps_but_keeps_turns_apart():
    entries = (Entry("assistant", "resposta um"), Entry("user", "pergunta"), Entry("tool", "busca", "x"),
               Entry("tool", "busca", "y"), Entry("assistant", "resposta dois"))
    t = make_tester(entries=entries)
    t.app.model = t.model.set(prefs=t.model.prefs.set(compact=True))
    lines = [line.split("  ╭")[0].split("  │")[0].rstrip() for line in t.send(Tick()).screen().split("\n")]
    at = {name: next(i for i, line in enumerate(lines) if name in line)
          for name in ("resposta um", "pergunta", "busca(x)", "busca(y)", "resposta dois")}
    assert at["pergunta"] - at["resposta um"] == 2 and at["busca(x)"] - at["pergunta"] == 2
    assert at["busca(y)"] - at["busca(x)"] == 1 and at["resposta dois"] - at["busca(y)"] == 2


def test_side_panel_shows_context_cost_and_collapses_sections():
    limits = {"x/y": (200_000, 1e-6, 5e-6)}
    assert models._model_limits({"context_length": 200_000, "pricing": {"prompt": "0.000001", "completion": "5e-6"}}) \
        == limits["x/y"]
    assert models._model_limits({"pricing": "lixo"}) == (0, 0.0, 0.0)
    m = update(Chat(model="x/y", api_key="k"), models.ModelsLoaded((("x/y", "200k"),), limits))
    m = update(m.set(entries=(Entry("user", "primeira pergunta"), Entry("read", "README.md", "9 linhas")), run=1),
               Done(1, (), (10_000, 2_000), 50_000))[0]
    assert m.context == 50_000 and m.cost == pytest.approx(0.02)
    t = make_tester()
    t.app.model = m
    screen = t.send(Tick()).screen()
    assert "primeira pergunta" in screen and "25% used" in screen and "50K / 200K" in screen
    assert "spent $0.02" in screen and "README.md" in screen and "branch" in screen
    t.click(("side", "Files"))
    assert "▸ Files  1" in t.screen() and t.model.closed == {"Files"}
    t.click(("side", "Files"))
    assert "▾ Files" in t.screen()
    assert commands.do_clear(t.model).context == 0 and commands.do_clear(t.model).cost == 0


def test_rename_by_click_and_by_command_is_saved_with_the_session():
    t = make_tester(entries=(Entry("user", "primeira pergunta"),), session="20261123-101010")
    screen = t.send(Tick()).screen()
    assert "primeira pergunta" in screen and "✎" in screen and "▾ Environment" not in screen and "branch" in screen
    t.click("title")
    assert "Rename" in t.screen()
    t.press("ctrl+a", *"Jogo do Palmeiras", "enter")
    assert t.model.title == "Jogo do Palmeiras" and "Jogo do Palmeiras" in t.screen()
    t.press(*"/rename Outro nome", "enter")
    assert t.model.title == "Outro nome" and t.model.name == "Outro nome"
    store.save_session(t.model.session, "x/y", [], (), t.model.title)()
    assert store.list_sessions() == [("20261123-101010", "Outro nome")]
    loaded = store.load_session("20261123-101010")()
    assert update(t.model.set(title=""), loaded).title == "Outro nome"
    assert commands.do_clear(t.model).name == "New conversation"
