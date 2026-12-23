"""Chat update: one handler per message, with the tuitela decorators."""

from __future__ import annotations

from pathlib import Path

from explorer.update import DISK_LOOK
from explorer.update import update as explorer_update

from tuitela import Change, Click, Key, Scroll, SetLook, Update, set_at

from ..agent.background import CommandSeen
from ..agent.bridge import Ask, Changed, Traced
from ..agent.mail import Mailed, MailWaiting, WhoIsOpen, look_at_mail
from ..agent.models import ModelsFailed, ModelsLoaded
from ..agent.project import look
from ..agent.store import SessionFailed, SessionLoaded, save_prompt
from ..agent.stream import STOPPED, Compacted, Delta, Done, Failed, Planned, Thought, ToolCall, ToolResult
from ..agent.team import TaskAssigned, TaskDetached, TaskEnded, TaskStep
from .bench.update import (
    Closed,
    OpenFile,
    after_close,
    agent_wrote,
    cmd_files,
    edit_marked,
    files_path,
    follow_disk,
    open_picked,
)
from .chats import (
    blank,
    cmd_chats,
    cmd_new,
    elsewhere,
    moved_to,
    new_run,
    new_talk,
    next_chat,
    open_chat,
    previous_chat,
)
from .commands import (
    autosave,
    cmd_clear,
    cmd_focus,
    cmd_settings,
    cmd_terminal,
    complete,
    menu_items,
    next_mode,
    on_menu_key,
    run_command,
    setting_changed,
    toggle_entry,
    toggle_raw,
)
from .config import DEBUG_KEY, FILES_KEY, FOCUS_KEY, MENU_ROWS, NO_KEY, TERMINAL_KEY
from .debug import cmd_debug, traced
from .intro import end_intro
from .mail import mail_waiting, mailed, who_is_open
from .mentions import attach_files
from .requests import request_dialog, settle
from .state import Chat, Edit, Entry, counted
from .tasks import assigned, command_seen, detached, ended, follow_command, look_at_commands, settle_agents, stepped
from .tool_text import short_result
from .turns import begin

MAX_PROMPTS = 500
COMMAND_POLL = 2.0  # seconds between two looks at the background commands
SAVED_FIELDS = ("role", "text", "detail", "open", "received")  # what a resumed message brings back

update = Update()


@update.on((Key, Click), when="playing_intro")
def skip_intro(m: Chat, msg):
    """Any key or click ends the animation; ctrl+c still reaches its own handler."""
    return None if isinstance(msg, Key) and msg.name == "ctrl+c" else end_intro(m)


# ---------------------------------------------------------------- sending


def send_prompt(m: Chat):
    prompt = m.draft.value.strip()
    if not prompt:
        return m
    if prompt.startswith("/"):
        return run_command(m)
    if m.busy:
        return m
    if not m.ready:
        said = bool(m.entries) and m.entries[-1].text == NO_KEY  # enter again: once is enough
        return m if said else m.add(Entry("error", NO_KEY))  # the message stays in the field
    full, read = attach_files(m.root, prompt)
    m, answer = begin(m, full)
    m = m.add(Entry("user", prompt)).set(draft=m.draft.clear(), scroll=0, menu=0, hist_pos=-1, woken=0,
                                         prompts=(m.prompts + (prompt,))[-MAX_PROMPTS:])
    for name, lines in read:
        m = m.add(Entry("read", name, counted(lines, "line")))
    return m, [answer, save_prompt(prompt), autosave(m)]


# ---------------------------------------------------------------- stream


@update.on((Delta, Thought, ToolCall, ToolResult, Changed, Ask, Done, Failed, Compacted, TaskAssigned, TaskStep,
            TaskDetached, TaskEnded, WhoIsOpen, Mailed, Traced, Planned))
def by_run(m: Chat, msg):
    """Each message goes to the conversation whose agent sent it; one from an answer already dropped goes nowhere."""
    if msg.run == m.run:
        return None  # None: goes on to the right handler
    there = next((t for t in m.others if t.run == msg.run), None)
    if there is not None:
        return elsewhere(m, there, msg, update)
    if isinstance(msg, Ask):
        settle(msg)  # deny it, so the agent can finish
    if isinstance(msg, WhoIsOpen) and not msg.future.done():
        msg.future.set_result(())
    return m


@update.on(Changed)
def on_changed(m: Chat, msg: Changed):
    """The file goes to the end of the list, with every change of this conversation in one diff."""
    before = next((e.diff for e in m.edits if e.path == msg.path), "")
    diff = "\n".join(part for part in (before, msg.diff) if part)
    return agent_wrote(m.set(edits=(*(e for e in m.edits if e.path != msg.path), Edit(msg.path, diff))), msg.path)


@update.on(Planned)
def on_planned(m: Chat, msg: Planned) -> Chat:
    return m.set(plan=msg.steps)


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
    return m.add(Entry("tool", msg.name, msg.args, call=msg.call))


@update.on(ToolResult)
def on_tool_result(m: Chat, msg: ToolResult) -> Chat:
    """The result goes to the call it answers: tools running side by side end in any order."""
    i = next((i for i in range(len(m.entries) - 1, -1, -1)
              if m.entries[i].role == "tool" and m.entries[i].call == msg.call), None)
    if i is None:
        return m
    e = m.entries[i]
    m = follow_command(m, e, msg.content)
    return m.set(entries=set_at(m.entries, i, e.set(detail=f"{e.detail}\n{short_result(msg.content)}",
                                                    received=msg.content)))


@update.on(Done)
def on_done(m: Chat, msg: Done):
    i, o = msg.tokens
    _, price_in, price_out = m.limits.get(m.model_name, (0, 0.0, 0.0))
    m = m.set(busy=False, history=msg.history, tokens=(m.tokens[0] + i, m.tokens[1] + o), token=None,
              context=msg.context or m.context, cost=m.cost + i * price_in + o * price_out,
              **look(m.root))
    m = settle_agents(m)
    return m, [autosave(m), look_at_mail(m.number, m.inbox)]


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
    return m, [autosave(m), look_at_mail(m.number, m.inbox)]


@update.on(Failed)
def on_failed(m: Chat, msg: Failed):
    """The failed turn stays in the history, so "what went wrong?" has an answer."""
    m = m.add(Entry("error", msg.error)).set(busy=False, token=None, history=msg.history or m.history,
                                             failed=msg.error != STOPPED, **look(m.root))
    m = settle_agents(m)
    m = traced(m, Traced(msg.run, "error", "the turn ended", msg.error))
    return m, autosave(m)


# ---------------------------------------------------------------- sub-agents, background commands, other chats

update.on(Traced)(traced)
update.on(TaskAssigned)(assigned)
update.on(TaskStep)(stepped)
update.on(TaskDetached)(detached)
update.on(TaskEnded)(ended)
update.on(CommandSeen)(command_seen)
update.every(COMMAND_POLL, when="commands_running")(look_at_commands)
update.on(WhoIsOpen)(who_is_open)
update.on(Mailed)(mailed)
update.on(MailWaiting)(mail_waiting)


# ---------------------------------------------------------------- agent requests (permission, question)


@update.on(Ask)
def on_ask(m: Chat, msg: Ask):
    aid = m.ask_seq + 1
    return m.set(ask_seq=aid, asks=m.asks + ((aid, msg),)), request_dialog(aid, msg)


# ---------------------------------------------------------------- cmd replies


@update.on(ModelsLoaded)
def on_models(m: Chat, msg: ModelsLoaded) -> Chat:
    return m.set(models=msg.models, limits=msg.limits)


@update.on(ModelsFailed)
def on_models_failed(m: Chat, msg: ModelsFailed) -> Chat:
    return m.add(Entry("error", f"could not list the models ({msg.error}); using the built-in list"))


@update.on(SessionLoaded)
def session_loaded(m: Chat, msg: SessionLoaded):
    """A saved conversation comes back in its project; one already open is only shown."""
    there = next((t for t in m.talks if t.session == msg.id), None)
    if there is not None:
        return open_chat(m, there.number)
    root = Path(msg.root) if msg.root and Path(msg.root).is_dir() else m.root
    m = moved_to(m, root) if blank(m) else new_talk(m, root)
    entries = tuple(Entry(**{k: e[k] for k in SAVED_FIELDS if k in e}) for e in msg.entries)
    note = Entry("info", f"conversation `{msg.id}` resumed ({len(entries)} messages)")
    tokens = msg.usage.get("tokens") or (0, 0)
    return m.set(entries=entries + (note,), history=msg.history, session=msg.id, scroll=0, title=msg.title,
                 tokens=(int(tokens[0]), int(tokens[1])), context=int(msg.usage.get("context") or 0),
                 cost=float(msg.usage.get("cost") or 0.0), plan=msg.plan)


@update.on(SessionFailed)
def session_failed(m: Chat, msg: SessionFailed) -> Chat:
    return m.add(Entry("error", f"could not open the conversation: {msg.error}"))


@update.on(SetLook)
def theme_changed(m: Chat) -> Chat:
    return m


# ---------------------------------------------------------------- mouse (the icons and sections call their own)


@update.on(Click, target=("menu", int))
def click_menu(m: Chat, msg: Click):
    """Click a row of the / or @ dropdown: mark it and accept it, like enter."""
    items = menu_items(m)
    if not items:
        return m
    first = max(0, min(m.menu, len(items) - 1) - MENU_ROWS + 1)  # the dropdown shows a window of the list
    m = m.set(menu=min(first + msg.target[1], len(items) - 1))
    return complete(m) if items[0].file is not None else run_command(m)


update.key(TERMINAL_KEY)(cmd_terminal)  # the shell never gets this key: it comes here, and hides the pane


update.key(FILES_KEY)(cmd_files)
update.key(FOCUS_KEY)(cmd_focus)
update.key(DEBUG_KEY)(cmd_debug)
update.key("e", when="file_marked")(edit_marked)  # before the explorer's own, which starts $EDITOR
update.on(OpenFile)(open_picked)
update.on(Closed)(after_close)
update.every(DISK_LOOK, when="bench_shown")(follow_disk)
update.mount(files_path, explorer_update, when="tree_shown")


@update.key("ctrl+r")
def toggle_latest_raw(m: Chat) -> Chat:
    """Show or hide the latest answer exactly as it was received (other messages: click the bullet)."""
    for i in range(len(m.entries) - 1, -1, -1):
        if m.entries[i].role == "assistant":
            return toggle_raw(m, i)
    return m


@update.on(Scroll)
def on_scroll(m: Chat, msg: Scroll) -> Chat:
    return m.set(scroll=max(0, m.scroll - msg.delta * 3))


# ---------------------------------------------------------------- keyboard


def cancel_run(m: Chat) -> Chat:
    if m.token is None:  # compacting: there is no stream to stop, so just drop the answer when it comes
        return new_run(m).set(busy=False).add(Entry("info", "stopped"))
    m.token.cancel()  # side effect on purpose: stops the stream in progress
    return m


update.key("ctrl+c", when="busy")(cancel_run)  # not busy: ctrl+c is the App's quit key (asks first)


@update.key("ctrl+o")
def toggle_latest_thinking(m: Chat) -> Chat:
    """Open/close only the latest thinking (the others: click the header)."""
    for i in range(len(m.entries) - 1, -1, -1):
        if m.entries[i].role == "thinking":
            return toggle_entry(m, i)
    return m


update.key("f2", when="idle")(cmd_settings)
update.key("ctrl+n")(cmd_new)
update.key("ctrl+g")(cmd_chats)
update.key("alt+up")(previous_chat)
update.key("alt+down")(next_chat)


@update.key("f4")
def toggle_chats(m: Chat):
    return setting_changed(m, Change("chats", not m.prefs.chats))


@update.key("shift+tab", when="idle")
def switch_mode(m: Chat):
    return None if menu_items(m) else next_mode(m)  # None: the open menu takes it (it moves up)


@update.key("ctrl+b")
def toggle_sidebar(m: Chat):
    return setting_changed(m, Change("sidebar", not m.prefs.sidebar))


@update.key("ctrl+l", when="idle")
def ctrl_l(m: Chat):
    return cmd_clear(m, "")


@update.key("esc", when="busy")
def esc(m: Chat):
    return None if menu_items(m) else cancel_run(m)  # None: the open menu takes it (it closes)


def browse(m: Chat, step: int) -> Chat:
    """↑/↓ on an empty field (or already browsing) walks through the previous prompts."""
    if not m.prompts:
        return m
    pos = (len(m.prompts) if m.hist_pos < 0 else m.hist_pos) + step
    if pos >= len(m.prompts):
        return m.set(hist_pos=-1, draft=m.draft.clear())
    return m.set(hist_pos=max(0, pos), draft=m.draft.set_text(m.prompts[max(0, pos)]))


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
    return None
