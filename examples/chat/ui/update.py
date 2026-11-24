"""Chat update: one handler per message, with the tuitela decorators."""

from __future__ import annotations

from dataclasses import asdict

from pydantic_ai import CancellationToken

from tuitela import (
    Box,
    Cancelled,
    Changed,
    Click,
    Code,
    Confirmed,
    Key,
    MouseMove,
    Paste,
    Picked,
    Prompted,
    Release,
    Scroll,
    SetTheme,
    Text,
    Update,
    choose,
    copy,
    every,
    quit,
    set_at,
    toast,
)
from tuitela.widgets.terminal import TerminalExited, TerminalOutput

from ..agent.bridge import Ask
from ..agent.build import resolve_model
from ..agent.models import ModelsFailed, ModelsLoaded
from ..agent.store import SessionFailed, SessionLoaded, load_session, save_prefs, save_prompt, save_session
from ..agent.stream import Compacted, Delta, Done, Failed, Request, Thought, ToolCall, ToolResult, ask
from .commands import (
    BY_NAME,
    ask_exit,
    cmd_clear,
    cmd_rename,
    cmd_settings,
    cmd_terminal,
    complete,
    do_clear,
    help_dialog,
    menu_items,
    next_mode,
    on_menu_key,
    run_command,
)
from .config import INTRO_FRAMES, INTRO_TICK, MENU_ROWS, TERMINAL_KEY, TICK
from .mentions import attach_files
from .state import Chat, Entry, IntroTick, Tick

MAX_PROMPTS = 500
TERMINAL_INPUT = (Key, Paste, Scroll, Click, MouseMove, Release)  # what the open terminal pane may take

update = Update()


def subscriptions(m: Chat):
    """The spinner only runs while the model answers; the opening animation has its own, faster tick."""
    if m.playing_intro:
        return [every(INTRO_TICK, IntroTick())]
    return [every(TICK, Tick())] if m.busy else []


@update.on(IntroTick)
def on_intro_tick(m: Chat) -> Chat:
    return m.set(intro=m.intro + 1)


@update.on((Key, Click), when=lambda m: m.playing_intro)
def skip_intro(m: Chat, msg):
    """Any key or click ends the animation; ctrl+c still reaches its own handler."""
    return None if isinstance(msg, Key) and msg.name == "ctrl+c" else m.set(intro=INTRO_FRAMES)


# ---------------------------------------------------------------- sending


def send_prompt(m: Chat):
    prompt = m.draft.value.strip()
    if not prompt or m.busy:
        return m
    if prompt.startswith("/"):
        return run_command(m)
    if not m.ready:
        return m.add(Entry("error", "set OPENROUTER_API_KEY to chat")).set(draft=m.draft.clear())
    run = m.run + 1
    token = CancellationToken()
    full, read = attach_files(prompt)
    m = m.add(Entry("user", prompt)).set(draft=m.draft.clear(), busy=True, run=run, started=m.frame, token=token,
                                         scroll=0, menu=0, prompts=(m.prompts + (prompt,))[-MAX_PROMPTS:],
                                         hist_pos=-1)
    for name, lines in read:
        m = m.add(Entry("read", name, f"{lines} lines"))
    req = Request(resolve_model(m.model, m.api_key), full, m.history, run, token, m.effort, m.mode, m.remembered)
    return m, [ask(req), save_prompt(prompt)]


def autosave(m: Chat):
    if not m.session:
        return None
    usage = {"tokens": list(m.tokens), "context": m.context, "cost": m.cost}
    return save_session(m.session, m.model_name, [asdict(e) for e in m.entries], m.history, m.title, usage)


# ---------------------------------------------------------------- stream


@update.on((Delta, Thought, ToolCall, ToolResult, Ask, Done, Failed, Compacted))
def ignore_stale(m: Chat, msg):
    if msg.run == m.run:
        return None  # None: goes on to the right handler
    if isinstance(msg, Ask) and not msg.future.done():
        msg.future.set_result(None)  # request from an old answer: deny it so the agent can finish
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
    return m.set(entries=set_at(m.entries, i, e.set(detail=f"{e.detail}\n{summary(msg.content)}",
                                                    received=msg.content)))


def summary(content: str) -> str:
    text = content.strip()
    lines = text.count("\n") + 1
    return f"{lines} lines" if lines > 1 else text[:80]


@update.on(Done)
def on_done(m: Chat, msg: Done):
    i, o = msg.tokens
    _, price_in, price_out = m.limits.get(m.model_name, (0, 0.0, 0.0))
    m = m.set(busy=False, history=msg.history, tokens=(m.tokens[0] + i, m.tokens[1] + o), token=None,
              context=msg.context or m.context, cost=m.cost + i * price_in + o * price_out)
    return m, autosave(m)


@update.on(Compacted)
def on_compacted(m: Chat, msg: Compacted):
    """The summary replaces the history sent to the model; the messages on screen stay."""
    i, o = msg.tokens
    _, price_in, price_out = m.limits.get(m.model_name, (0, 0.0, 0.0))
    before = m.context or i  # the request that wrote the summary carried the whole history
    m = m.set(busy=False, history=msg.history, context=o, tokens=(m.tokens[0] + i, m.tokens[1] + o),
              cost=m.cost + i * price_in + o * price_out)
    note = f"conversation compacted: {before:,} → about {o:,} tokens of context\n\n{msg.summary}"
    m = m.add(Entry("info", note))
    return m, autosave(m)


@update.on(Failed)
def on_failed(m: Chat, msg: Failed):
    """The failed turn stays in the history, so "what went wrong?" has an answer."""
    m = m.add(Entry("error", msg.error)).set(busy=False, token=None, history=msg.history or m.history)
    return m, autosave(m)


# ---------------------------------------------------------------- agent requests (permission, question)


@update.on(Ask)
def on_ask(m: Chat, msg: Ask):
    aid = m.ask_seq + 1
    subject = Code(msg.subject, msg.language, line_numbers=False) if msg.language else Text(msg.subject)
    body = [Text(""), Box(subject, style="on $bg", padding=(0, 1))]
    if msg.reason:
        body.append(Text(msg.reason, style="$muted"))
    question = "The assistant wants to:" if msg.kind == "permission" else "The assistant asks:"
    dialog = choose(question, msg.options, title=msg.title, tag=("ask", aid), body=body)
    return m.set(ask_seq=aid, asks=m.asks + ((aid, msg),)), dialog


def answer(m: Chat, aid: int, value: str | None) -> Chat:
    req = dict(m.asks).get(aid)
    if req is not None and not req.future.done():
        req.future.set_result(value)  # side effect on purpose: unblocks the waiting agent
    return m.set(asks=tuple(a for a in m.asks if a[0] != aid))


@update.on(Picked, tag=("ask", int))
def ask_picked(m: Chat, msg: Picked) -> Chat:
    return answer(m, msg.tag[1], msg.value)


@update.on(Cancelled, tag=("ask", int))
def ask_cancelled(m: Chat, msg: Cancelled) -> Chat:
    return answer(m, msg.tag[1], None)


# ---------------------------------------------------------------- dialog and cmd replies


@update.on(ModelsLoaded)
def on_models(m: Chat, msg: ModelsLoaded) -> Chat:
    return m.set(models=msg.models, limits=msg.limits)


@update.on(ModelsFailed)
def on_models_failed(m: Chat, msg: ModelsFailed) -> Chat:
    return m.add(Entry("error", f"could not list the models ({msg.error}); using the built-in list"))


@update.on(Confirmed, tag="clear")
def confirmed_clear(m: Chat) -> Chat:
    return do_clear(m)


@update.on(Confirmed, tag="exit")
def confirmed_exit(m: Chat):
    quit()


@update.on(Picked, tag=("option", str))
def option_picked(m: Chat, msg: Picked):
    """The value chosen in the picker of /model, /permissions or /thinking."""
    return BY_NAME[msg.tag[1]].run(m, msg.value)


@update.on(Picked, tag="resume")
def resume_picked(m: Chat, msg: Picked):
    return m, load_session(msg.value)


@update.on(SessionLoaded)
def session_loaded(m: Chat, msg: SessionLoaded) -> Chat:
    entries = tuple(Entry(**{k: e[k] for k in ("role", "text", "detail", "open") if k in e}) for e in msg.entries)
    note = Entry("info", f"conversation `{msg.id}` resumed ({len(entries)} messages)")
    tokens = msg.usage.get("tokens") or (0, 0)
    return m.set(entries=entries + (note,), history=msg.history, session=msg.id, scroll=0, title=msg.title,
                 tokens=(int(tokens[0]), int(tokens[1])), context=int(msg.usage.get("context") or 0),
                 cost=float(msg.usage.get("cost") or 0.0))


@update.on(SessionFailed)
def session_failed(m: Chat, msg: SessionFailed) -> Chat:
    return m.add(Entry("error", f"could not open the conversation: {msg.error}"))


@update.on(Changed, tag="settings")
def setting_changed(m: Chat, msg: Changed):
    """Each change in the settings dialog applies at once; the screen preferences are saved."""
    if msg.key in ("mode", "effort"):
        return m.set(**{msg.key: msg.value})
    prefs = m.prefs.set(**{msg.key: msg.value})
    return m.set(prefs=prefs), save_prefs(asdict(prefs))


@update.on(SetTheme)
def theme_changed(m: Chat) -> Chat:
    return m


# ---------------------------------------------------------------- mouse


def toggle_entry(m: Chat, i: int) -> Chat:
    e = m.entries[i]
    return m.set(entries=set_at(m.entries, i, e.set(open=not e.open)))


@update.on(Click, target="title")
def click_title(m: Chat):
    return cmd_rename(m)


@update.on(Prompted, tag="rename")
def renamed(m: Chat, msg: Prompted):
    m = cmd_rename(m, msg.value) if msg.value.strip() else m.set(title="")  # empty goes back to the first prompt
    return m, autosave(m)


@update.on(Click, target=("side", str))
def click_section(m: Chat, msg: Click) -> Chat:
    """Open or collapse a side panel section."""
    return m.set(closed=m.closed ^ {msg.target[1]})


@update.on(Click, target=("menu", int), when=lambda m: not m.busy)
def click_menu(m: Chat, msg: Click):
    """Click a row of the / or @ dropdown: mark it and accept it, like enter."""
    items = menu_items(m)
    if not items:
        return m
    first = max(0, min(m.menu, len(items) - 1) - MENU_ROWS + 1)  # the dropdown shows a window of the list
    m = m.set(menu=min(first + msg.target[1], len(items) - 1))
    return complete(m) if items[0].file is not None else run_command(m)


update.key(TERMINAL_KEY)(cmd_terminal)


@update.on(TerminalOutput)
def terminal_output(m: Chat, msg: TerminalOutput) -> Chat:
    return m.set(term=m.term.handle(msg)) if m.term is not None and m.term.handles(msg) else m


@update.on(TerminalExited)
def terminal_exited(m: Chat, msg: TerminalExited) -> Chat:
    """The shell ended (exit, ctrl+d): close the pane and say so."""
    if m.term is None or not m.term.handles(msg):
        return m
    how = msg.error or f"status {msg.status}"
    return m.set(term=None, term_open=False).add(Entry("info", f"terminal closed ({how})"))


def route(m: Chat, msg):
    """The App's update. While the terminal pane is open it owns the keyboard, paste and wheel (ctrl+c is
    the shell's); what it does not take, such as its hide key, goes on to the chat."""
    if m.term_open and m.term is not None and isinstance(msg, TERMINAL_INPUT):
        if m.term.handles(msg):
            return m.set(term=m.term.handle(msg))
        if isinstance(msg, (Key, Paste)) and getattr(msg, "name", None) != TERMINAL_KEY:
            return m  # typed while the shell cannot take it: never falls into the prompt behind the pane
    return update(m, msg)


@update.on(MouseMove)
def on_hover(m: Chat, msg: MouseMove) -> Chat:
    """Remember what is under the mouse, so the view can show its tooltip."""
    return m if msg.target == m.hover else m.set(hover=msg.target)


@update.on(Click, target=("copy", int))
def click_copy(m: Chat, msg: Click):
    return m, [copy(m.entries[msg.target[1]].text), toast("answer copied to the clipboard", "success")]


update.on(Click, target="mode", when=lambda m: not m.busy)(next_mode)


def toggle_raw(m: Chat, i: int) -> Chat:
    e = m.entries[i]
    return m.set(entries=set_at(m.entries, i, e.set(raw=not e.raw)))


@update.on(Click, target=("raw", int))
def click_raw(m: Chat, msg: Click) -> Chat:
    return toggle_raw(m, msg.target[1])


@update.key("ctrl+r")
def toggle_latest_raw(m: Chat) -> Chat:
    """Show or hide the latest answer exactly as it was received (other messages: click the bullet)."""
    for i in range(len(m.entries) - 1, -1, -1):
        if m.entries[i].role == "assistant":
            return toggle_raw(m, i)
    return m


@update.on(Click, target=("entry", int))
def click_entry(m: Chat, msg: Click) -> Chat:
    return toggle_entry(m, msg.target[1])


@update.on(Scroll)
def on_scroll(m: Chat, msg: Scroll) -> Chat:
    return m.set(scroll=max(0, m.scroll - msg.delta * 3))


# ---------------------------------------------------------------- keyboard


def cancel_run(m: Chat) -> Chat:
    if m.token is None:  # compacting: there is no stream to stop, so just drop the answer when it comes
        return m.set(busy=False, run=m.run + 1).add(Entry("info", "stopped"))
    m.token.cancel()  # side effect on purpose: stops the stream in progress
    return m


@update.key("ctrl+c")
def ctrl_c(m: Chat):
    return cancel_run(m) if m.busy else ask_exit(m)


@update.key("ctrl+o")
def toggle_latest_thinking(m: Chat) -> Chat:
    """Open/close only the latest thinking (the others: click the header)."""
    for i in range(len(m.entries) - 1, -1, -1):
        if m.entries[i].role == "thinking":
            return toggle_entry(m, i)
    return m


@update.key("?", when=lambda m: not m.draft.value and not m.busy)
def question_mark(m: Chat):
    return m, help_dialog()


update.key("f2", when=lambda m: not m.busy)(cmd_settings)
update.key("shift+tab", when=lambda m: not m.busy and not menu_items(m))(next_mode)


@update.key("ctrl+b")
def toggle_sidebar(m: Chat):
    return setting_changed(m, Changed("settings", "sidebar", not m.prefs.sidebar))


@update.key("ctrl+l", when=lambda m: not m.busy)
def ctrl_l(m: Chat):
    return cmd_clear(m, "")


@update.key("esc", when=lambda m: m.busy)
def esc(m: Chat) -> Chat:
    return cancel_run(m)


def browse(m: Chat, step: int) -> Chat:
    """↑/↓ on an empty field (or already browsing) walks through the previous prompts."""
    if not m.prompts:
        return m
    pos = (len(m.prompts) if m.hist_pos < 0 else m.hist_pos) + step
    if pos >= len(m.prompts):
        return m.set(hist_pos=-1, draft=m.draft.clear())
    return m.set(hist_pos=max(0, pos), draft=m.draft.set_text(m.prompts[max(0, pos)]))


@update.on(Paste, when=lambda m: not m.busy)
def on_paste(m: Chat, msg: Paste) -> Chat:
    """Pasted text goes whole into the field (line breaks become spaces), without sending midway."""
    return m.set(draft=m.draft.paste(msg.text), hist_pos=-1)


@update.on(Key)
def on_key(m: Chat, key: Key):
    items = menu_items(m)
    if items:
        handled = on_menu_key(m, key, items)
        if handled is not None:
            return handled
    match key.name:
        case "up" if not m.busy and (not m.draft.value or m.hist_pos >= 0):
            return browse(m, -1)
        case "down" if m.hist_pos >= 0:
            return browse(m, 1)
        case "enter":
            return send_prompt(m)
        case "pgup":
            return m.set(scroll=m.scroll + 10)
        case "pgdn":
            return m.set(scroll=max(0, m.scroll - 10))
    draft = m.draft.handle(key)
    changed = draft.value != m.draft.value
    return m.set(draft=draft, menu=0 if changed else m.menu,
                 hist_pos=-1 if changed else m.hist_pos)
