"""Update do chat: um handler por mensagem, com os decoradores do tela."""

from __future__ import annotations

from dataclasses import asdict

from pydantic_ai import CancellationToken

from tela import (
    Box, Cancelled, Click, Code, Confirmed, Key, Paste, Picked, Scroll, SetTheme, Text, Update, choose, edit, every, quit,
    set_at,
)

from ..agent.bridge import Ask
from ..agent.build import resolve_model
from ..agent.models import ModelsFailed, ModelsLoaded
from ..agent.store import SessionFailed, SessionLoaded, load_session, save_prompt, save_session
from ..agent.stream import Delta, Done, Failed, Request, Thought, ToolCall, ToolResult, ask
from .commands import ask_exit, cmd_clear, do_clear, help_dialog, menu_items, on_menu_key, run_command
from .config import TICK
from .mentions import attach_files
from .state import Chat, Entry, Tick

MAX_PROMPTS = 500

update = Update()


def subscriptions(m: Chat):
    """O spinner só anda enquanto o modelo responde."""
    return [every(TICK, Tick())] if m.busy else []


# ---------------------------------------------------------------- envio


def send_prompt(m: Chat):
    prompt = m.draft.strip()
    if not prompt or m.busy:
        return m
    if prompt.startswith("/"):
        return run_command(m)
    if not m.ready:
        return m.add(Entry("error", "defina OPENROUTER_API_KEY para conversar")).set(draft="", cursor=0)
    run = m.run + 1
    token = CancellationToken()
    full, read = attach_files(prompt)
    m = m.add(Entry("user", prompt)).set(draft="", cursor=0, busy=True, run=run, started=m.frame, token=token,
                                         scroll=0, menu=0, prompts=(m.prompts + (prompt,))[-MAX_PROMPTS:],
                                         hist_pos=-1)
    for name, lines in read:
        m = m.add(Entry("read", name, f"{lines} linhas"))
    req = Request(resolve_model(m.model, m.api_key), full, m.history, run, token, m.effort, m.mode, m.remembered)
    return m, [ask(req), save_prompt(prompt)]


def autosave(m: Chat):
    if not m.session:
        return None
    return save_session(m.session, m.model_name, [asdict(e) for e in m.entries], m.history)


# ---------------------------------------------------------------- stream


@update.on((Delta, Thought, ToolCall, ToolResult, Ask, Done, Failed))
def ignore_stale(m: Chat, msg):
    if msg.run == m.run:
        return None  # None: segue para o handler certo
    if isinstance(msg, Ask) and not msg.future.done():
        msg.future.set_result(None)  # pedido de uma resposta antiga: nega para o agente terminar
    return m


@update.on(Tick)
def on_tick(m: Chat) -> Chat:
    return m.set(frame=m.frame + 1)


@update.on(Delta)
def on_delta(m: Chat, msg: Delta) -> Chat:
    last = m.entries[-1]
    if last.role == "assistant":
        return m.replace_last(last.set(text=last.text + msg.text))
    return m.add(Entry("assistant", msg.text))


@update.on(Thought)
def on_thought(m: Chat, msg: Thought) -> Chat:
    last = m.entries[-1]
    if last.role == "thinking":
        return m.replace_last(last.set(text=last.text + msg.text))
    return m.add(Entry("thinking", msg.text))


@update.on(ToolCall)
def on_tool_call(m: Chat, msg: ToolCall) -> Chat:
    return m.add(Entry("tool", msg.name, msg.args))


@update.on(ToolResult)
def on_tool_result(m: Chat, msg: ToolResult) -> Chat:
    i = next((i for i in range(len(m.entries) - 1, -1, -1) if m.entries[i].role == "tool"), None)
    if i is None:
        return m
    e = m.entries[i]
    return m.set(entries=set_at(m.entries, i, e.set(detail=f"{e.detail}\n{summary(msg.content)}")))


def summary(content: str) -> str:
    text = content.strip()
    lines = text.count("\n") + 1
    return f"{lines} linhas" if lines > 1 else text[:80]


@update.on(Done)
def on_done(m: Chat, msg: Done):
    i, o = msg.tokens
    m = m.set(busy=False, history=msg.history, tokens=(m.tokens[0] + i, m.tokens[1] + o), token=None)
    return m, autosave(m)


@update.on(Failed)
def on_failed(m: Chat, msg: Failed) -> Chat:
    return m.add(Entry("error", msg.error)).set(busy=False, token=None)


# ---------------------------------------------------------------- pedidos do agente (permissão, pergunta)


@update.on(Ask)
def on_ask(m: Chat, msg: Ask):
    aid = m.ask_seq + 1
    subject = Code(msg.subject, msg.language, line_numbers=False) if msg.language else Text(msg.subject)
    body = [Text(""), Box(subject, style="on $bg", padding=(0, 1))]
    if msg.reason:
        body.append(Text(msg.reason, style="$muted"))
    question = "O assistente quer:" if msg.kind == "permission" else "O assistente pergunta:"
    dialog = choose(question, msg.options, title=msg.title, tag=("ask", aid), body=body)
    return m.set(ask_seq=aid, asks=m.asks + ((aid, msg),)), dialog


def answer(m: Chat, aid: int, value: str | None) -> Chat:
    req = dict(m.asks).get(aid)
    if req is not None and not req.future.done():
        req.future.set_result(value)  # efeito colateral de propósito: destrava o agente que está esperando
    return m.set(asks=tuple(a for a in m.asks if a[0] != aid))


@update.on(Picked, tag=("ask", int))
def ask_picked(m: Chat, msg: Picked) -> Chat:
    return answer(m, msg.tag[1], msg.value)


@update.on(Cancelled, tag=("ask", int))
def ask_cancelled(m: Chat, msg: Cancelled) -> Chat:
    return answer(m, msg.tag[1], None)


# ---------------------------------------------------------------- respostas de diálogos e cmds


@update.on(ModelsLoaded)
def on_models(m: Chat, msg: ModelsLoaded) -> Chat:
    return m.set(models=msg.models)


@update.on(ModelsFailed)
def on_models_failed(m: Chat, msg: ModelsFailed) -> Chat:
    return m.add(Entry("error", f"não deu para listar os modelos ({msg.error}); usando a lista fixa"))


@update.on(Confirmed, tag="clear")
def confirmed_clear(m: Chat) -> Chat:
    return do_clear(m)


@update.on(Confirmed, tag="exit")
def confirmed_exit(m: Chat):
    quit()


@update.on(Picked, tag="resume")
def resume_picked(m: Chat, msg: Picked):
    return m, load_session(msg.value)


@update.on(SessionLoaded)
def session_loaded(m: Chat, msg: SessionLoaded) -> Chat:
    entries = tuple(Entry(**{k: e[k] for k in ("role", "text", "detail", "open") if k in e}) for e in msg.entries)
    note = Entry("info", f"conversa `{msg.id}` retomada ({len(entries)} mensagens)")
    return m.set(entries=entries + (note,), history=msg.history, session=msg.id, scroll=0)


@update.on(SessionFailed)
def session_failed(m: Chat, msg: SessionFailed) -> Chat:
    return m.add(Entry("error", f"não deu para abrir a conversa: {msg.error}"))


@update.on(SetTheme)
def theme_changed(m: Chat) -> Chat:
    return m


# ---------------------------------------------------------------- mouse


def toggle_entry(m: Chat, i: int) -> Chat:
    e = m.entries[i]
    return m.set(entries=set_at(m.entries, i, e.set(open=not e.open)))


@update.on(Click, target=("entry", int))
def click_entry(m: Chat, msg: Click) -> Chat:
    return toggle_entry(m, msg.target[1])


@update.on(Scroll)
def on_scroll(m: Chat, msg: Scroll) -> Chat:
    return m.set(scroll=max(0, m.scroll - msg.delta * 3))


# ---------------------------------------------------------------- teclado


def cancel_run(m: Chat) -> Chat:
    m.token.cancel()  # efeito colateral de propósito: interrompe o stream em andamento
    return m


@update.key("ctrl+c")
def ctrl_c(m: Chat):
    return cancel_run(m) if m.busy else ask_exit(m)


@update.key("ctrl+o")
def toggle_latest_thinking(m: Chat) -> Chat:
    """Abre/fecha só o pensamento mais recente (os outros: clique no cabeçalho)."""
    for i in range(len(m.entries) - 1, -1, -1):
        if m.entries[i].role == "thinking":
            return toggle_entry(m, i)
    return m


@update.key("?", when=lambda m: not m.draft and not m.busy)
def question_mark(m: Chat):
    return m, help_dialog()


@update.key("ctrl+l", when=lambda m: not m.busy)
def ctrl_l(m: Chat):
    return cmd_clear(m, "")


@update.key("esc", when=lambda m: m.busy)
def esc(m: Chat) -> Chat:
    return cancel_run(m)


def browse(m: Chat, step: int) -> Chat:
    """↑/↓ no campo vazio (ou já navegando) passa pelos prompts anteriores."""
    if not m.prompts:
        return m
    pos = (len(m.prompts) if m.hist_pos < 0 else m.hist_pos) + step
    if pos >= len(m.prompts):
        return m.set(hist_pos=-1, draft="", cursor=0)
    text = m.prompts[max(0, pos)]
    return m.set(hist_pos=max(0, pos), draft=text, cursor=len(text))


@update.on(Paste, when=lambda m: not m.busy)
def on_paste(m: Chat, msg: Paste) -> Chat:
    """Texto colado entra inteiro no campo (quebras de linha viram espaço), sem enviar no meio."""
    text = " ".join(msg.text.splitlines())
    return m.set(draft=m.draft[: m.cursor] + text + m.draft[m.cursor :], cursor=m.cursor + len(text), hist_pos=-1)


@update.on(Key)
def on_key(m: Chat, key: Key):
    items = menu_items(m)
    if items:
        handled = on_menu_key(m, key, items)
        if handled is not None:
            return handled
    match key.name:
        case "up" if not m.busy and (not m.draft or m.hist_pos >= 0):
            return browse(m, -1)
        case "down" if m.hist_pos >= 0:
            return browse(m, 1)
        case "enter":
            return send_prompt(m)
        case "pgup":
            return m.set(scroll=m.scroll + 10)
        case "pgdn":
            return m.set(scroll=max(0, m.scroll - 10))
    draft, cursor = edit(m.draft, m.cursor, key)
    changed = draft != m.draft
    return m.set(draft=draft, cursor=cursor, menu=0 if changed else m.menu,
                 hist_pos=-1 if changed else m.hist_pos)
