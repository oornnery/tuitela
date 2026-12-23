"""Slash commands, the / and @ popup, and the help, clear and quit dialogs."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from tuitela import (
    THEMES,
    Change,
    Col,
    Field,
    Key,
    ListState,
    Row,
    SetLook,
    Setting,
    Text,
    Viewport,
    fuzzy_filter,
    fx,
    set_at,
)
from tuitela.core.pty import SUPPORTED as PTY_SUPPORTED
from tuitela.widgets.terminal import TerminalState

from ..agent.build import resolve_model
from ..agent.config import EFFORTS, MODES
from ..agent.store import list_sessions, load_session, save_prefs, save_session
from ..agent.stream import compact
from .bench.update import cmd_edit, cmd_files, edit_options, unsaved
from .changes import cmd_changes
from .chats import cmd_chats, cmd_close, cmd_new, cmd_project, new_run, switch
from .config import NO_KEY, TERMINAL_KEY
from .debug import cmd_debug
from .mentions import match_files, mention_at_cursor
from .notes import cmd_memory
from .plan import cmd_plan
from .state import Chat, Entry, counted
from .tasks import cmd_tasks

SHORTCUTS = (
    ("enter", "send the message"),
    ("esc", "stop the answer"),
    ("↑/↓", "previous prompts (empty field)"),
    ("pgup/pgdn", "scroll the conversation (or mouse wheel)"),
    ("/", "open the command menu"),
    ("@", "mention a file (sent with the message)"),
    ("ctrl+o", "open/close the latest thinking (click opens any)"),
    ("ctrl+r", "show the latest answer as received (click the bullet of any message)"),
    ("ctrl+n", "new chat (the others go on)"),
    ("ctrl+g", "find an open chat"),
    ("alt+↑/↓", "previous/next chat"),
    ("f2", "open settings (what is shown, permissions, thinking)"),
    ("shift+tab", "switch the permission mode"),
    ("ctrl+b", "show/hide the side panel"),
    ("f4", "show/hide the list of chats"),
    ("f3", "show/hide the terminal pane (your shell; f3 gives the keys back to the chat)"),
    ("f6", "show/hide the files of the project (enter edits one, :w saves it, :q closes it)"),
    ("f7", "focus mode: hide what surrounds the conversation"),
    ("f8", "show/hide the debug pane: each request, answer and tool of the agents"),
    ("ctrl+t", "switch the theme"),
    ("ctrl+l", "clear the conversation"),
    ("?", "open this help"),
    ("ctrl+c", "stop or quit (asks first)"),
)


@dataclass(frozen=True)
class Command:
    name: str
    help: str
    run: Callable[[Chat, str], Any]
    options: Callable[[Chat], list[tuple[str, str]]] | None = None
    anytime: bool = False  # also while the agent answers


def _rows(title: str, pairs) -> list:
    width = max(len(k) for k, _ in pairs) + 5  # a long description wraps under itself, not under the key
    return [Text(title, style="bold"),
            *(Row(Text(f"  {k}", style="bold $primary", width=width), Text(d, style="$muted")) for k, d in pairs)]


def help_dialog():
    body = Col(*_rows("Commands", [(f"/{c.name}", c.help) for c in COMMANDS]), Text(""), *_rows("Shortcuts", SHORTCUTS))
    return fx.alert(Viewport(body, grow=1), title="Help", width=72)  # a short terminal scrolls it with the wheel


def edited(m: Chat, text: str):
    """Each edit of the prompt (typed by the field itself): the popup starts over; a "?" typed in the empty
    field opens the help instead."""
    if text == "?" and not m.busy:
        return m.set(draft=Field()), help_dialog()
    return m.set(menu=0, hist_pos=-1)


def exit_question(m: Chat) -> str:
    """`App(confirm_quit=...)`: ctrl+c and /exit ask first."""
    working = sum(t.busy for t in m.talks)
    lost = (" 1 chat is still working: that answer is lost." if working == 1
            else f" {working} chats are still working: those answers are lost.")
    left = sum(len(t.commands) for t in m.talks)
    stops = f" {counted(left, 'background command')} will be stopped." if left else ""
    changed = unsaved(m)
    loses = f" Unsaved changes in {', '.join(changed)} are lost." if changed else ""
    return f"Quit tuitela chat?{lost if working else ''}{stops}{loses} Conversations stay saved in /resume."


def cmd_clear(m: Chat, _arg: str):
    if not m.entries:
        return m
    return m, fx.confirm("Delete all messages and the history sent to the model?", title="Clear conversation",
                      yes="Clear", danger=True, on_yes=do_clear)


def do_clear(m: Chat) -> Chat:
    # a background command goes on, so it stays in sight
    return m.set(entries=(), history=(), tokens=(0, 0), context=0, cost=0.0, scroll=0, title="", edits=(),
                 failed=False, unseen=False, tasks=m.commands, plan=(), trace=ListState(), woken=0)


MAX_TITLE = 60


def cmd_rename(m: Chat, arg: str = ""):
    """/rename name: name the conversation. Without a name, open a field to type one."""
    if not arg:
        return m, fx.prompt("Conversation name", title="Rename", text=m.name, on_submit=renamed)
    return m.set(title=arg.strip()[:MAX_TITLE])


def renamed(m: Chat, name: str):
    """The name typed in the rename dialog; empty goes back to the first prompt."""
    m = cmd_rename(m, name) if name.strip() else m.set(title="")
    return m, autosave(m)


def autosave(m: Chat):
    if not m.session:
        return None
    usage = {"tokens": list(m.tokens), "context": m.context, "cost": m.cost}
    return save_session(m.session, m.model_name, [asdict(e) for e in m.entries], m.history, m.title, usage,
                        str(m.root), m.plan)


def cmd_compact(m: Chat, _arg: str = ""):
    """/compact: replace the history sent to the model by a summary written by the model."""
    if not m.history:
        return m.add(Entry("info", "nothing to compact yet"))
    if not m.ready:
        return m.add(Entry("error", NO_KEY))
    m = new_run(m).set(busy=True, failed=False, started=time.monotonic(), token=None, scroll=0,
                       edits=tuple(e.set(seen=True) for e in m.edits))
    return m, compact(resolve_model(m.model, m.api_key), m.history, m.run)


def cmd_terminal(m: Chat, _arg: str = ""):
    """/terminal (f3): show or hide a pane with your own shell, in the project folder. The assistant
    cannot see or type in it; its commands still go through the Shell tool and the permission dialog."""
    if m.term_open:
        return m.set(term_open=False), fx.focus("draft")
    if not PTY_SUPPORTED:
        return m.add(Entry("error", "the terminal pane needs Linux, macOS or Windows 10 1809 or newer"))
    if m.term is not None and m.term.running:
        return m.set(term_open=True), fx.focus("term")
    term = TerminalState(id=f"chat-terminal-{m.number}", cwd=str(m.root), escape=(TERMINAL_KEY,))
    return m.set(term=term, term_open=True), [term.start(), fx.focus("term")]


def terminal_closed(m: Chat, number: int):
    """The shell of conversation `number` ended (exit, ctrl+d): close the pane, say so and give the keys back to the
    prompt. The conversation may be another one by now."""
    there = switch(m, number)
    if there.number != number or there.term is None:
        return m
    how = there.term.error or f"status {there.term.status}"
    there = there.set(term=None, term_open=False).add(Entry("info", f"terminal closed ({how})"))
    return (there, fx.focus("draft")) if number == m.number else switch(there, m.number)


def cmd_focus(m: Chat, _arg: str = "") -> Chat:
    """/focus (f7): hide what surrounds the conversation, or bring it back."""
    return m.set(focused=not m.focused)


def cmd_resume(m: Chat, _arg: str):
    sessions = list_sessions()  # reads only the conversations folder; fast enough for the update
    if not sessions:
        return m.add(Entry("info", "no saved conversations yet"))
    return m, fx.find([(name, name, title) for name, title in sessions], title="Resume conversation", on_pick=resume)


def resume(m: Chat, session: str):
    return m, load_session(session)


def cmd_model(m: Chat, arg: str) -> Chat:
    if not arg:
        return m.add(Entry("info", f"current model: `{m.model_name}`"))
    return m.set(model=arg).add(Entry("info", f"model: `{arg}`"))


def cmd_theme(m: Chat, arg: str):
    if not arg:
        return m, fx.pick_theme()
    if arg not in THEMES:
        return m.add(Entry("error", f"unknown theme: {arg}"))
    return m, fx.send(SetLook(theme=arg))


PREFS = (  # (Prefs field, label, help)
    ("markdown", "Markdown", "format answers: headings, lists, tables and code"),
    ("thinking", "Show thinking", "show the model's thinking (collapsed, click to open)"),
    ("tools", "Show tools", "show tool calls and files read"),
    ("header", "Header", "folder, mode, thinking, model and tokens at the top"),
    ("chats", "Chat list", "open conversations and what each one is doing (f4)"),
    ("sidebar", "Side panel", "context, plan, changes, files, tools, instructions and memory (ctrl+b)"),
    ("intro", "Opening animation", "the pixel logo when the chat opens"),
    ("compact", "Compact", "group the agent steps (thinking, tools); the rest stays apart"),
)


def cmd_settings(m: Chat, _arg: str = ""):
    items = [Setting(key, label, getattr(m.prefs, key), help=text) for key, label, text in PREFS]
    items += [
        Setting("mode", "Permissions", m.mode, options=tuple(dict(MODES)), help="when the assistant asks first"),
        Setting("effort", "Thinking", m.effort, options=tuple(dict(EFFORTS)), help="how much the model thinks first"),
    ]
    return m, fx.settings(items, title="Settings", on_change=setting_changed)


def setting_changed(m: Chat, change: Change):
    """Each change in the settings dialog applies at once; the screen preferences are saved."""
    if change.key in ("mode", "effort"):
        return m.set(**{change.key: change.value})
    prefs = m.prefs.set(**{change.key: change.value})
    return m.set(prefs=prefs), save_prefs(asdict(prefs))


def toggle_entry(m: Chat, i: int) -> Chat:
    """Open or close a thinking entry (a click on its header, ctrl+o for the latest)."""
    e = m.entries[i]
    return m.set(entries=set_at(m.entries, i, e.set(open=not e.open)))


def toggle_raw(m: Chat, i: int) -> Chat:
    """Show an answer as received, or formatted again (a click on its bullet or ≡, ctrl+r for the latest)."""
    e = m.entries[i]
    return m.set(entries=set_at(m.entries, i, e.set(raw=not e.raw)))


def toggle_section(m: Chat, name: str) -> Chat:
    """Open or collapse a side panel section (a click on its title)."""
    return m.set(closed=m.closed ^ {name})


def next_mode(m: Chat) -> Chat:
    """shift+tab: move to the next permission mode."""
    names = tuple(dict(MODES))
    return m.set(mode=names[(names.index(m.mode) + 1) % len(names)])


def _choice(field: str, options: tuple[tuple[str, str], ...], label: str):
    def run(m: Chat, arg: str) -> Chat:
        if arg not in dict(options):
            return m.add(Entry("error", f"use: {', '.join(dict(options))}"))
        return m.set(**{field: arg}).add(Entry("info", f"{label}: `{arg}`"))

    return run


def cmd_tokens(m: Chat, _arg: str) -> Chat:
    i, o = m.tokens
    return m.add(Entry("info", f"this conversation: **{i:,}** input tokens and **{o:,}** output tokens"))


def cmd_help(m: Chat, _arg: str = ""):
    return m, help_dialog()


def cmd_exit(m: Chat, _arg: str = ""):
    return m, fx.quit


def _mark(current: str, value: str) -> str:
    return "(current)" if value == current else ""


def model_options(m: Chat) -> list[tuple[str, str]]:
    return [(name, f"{desc}  {_mark(m.model_name, name)}") for name, desc in m.models]


def mode_options(m: Chat) -> list[tuple[str, str]]:
    return [(v, f"{d}  {_mark(m.mode, v)}") for v, d in MODES]


def effort_options(m: Chat) -> list[tuple[str, str]]:
    return [(v, f"{d}  {_mark(m.effort, v)}") for v, d in EFFORTS]


COMMANDS = (
    Command("help", "show the commands", cmd_help, anytime=True),
    Command("clear", "clear the conversation", cmd_clear),
    Command("new", "start another conversation (the others go on)", cmd_new, anytime=True),
    Command("resume", "resume a saved conversation", cmd_resume),
    Command("chats", "go to an open conversation", cmd_chats, anytime=True),
    Command("close", "take this conversation off the list (it stays saved)", cmd_close, anytime=True),
    Command("project", "open another folder", cmd_project, anytime=True),
    Command("rename", "name the conversation", cmd_rename),
    Command("compact", "summarize the conversation to free context", cmd_compact),
    Command("model", "switch the model (type to filter)", cmd_model,
            model_options),
    Command("permissions", "when to ask for permission (harness mode)", _choice("mode", MODES, "permissions"),
            mode_options),
    Command("thinking", "how much the model thinks", _choice("effort", EFFORTS, "thinking"),
            effort_options),
    Command("tasks", "see the sub-agents and background commands, or stop one", cmd_tasks, anytime=True),
    Command("plan", "see the steps the assistant wrote for itself", cmd_plan, anytime=True),
    Command("changes", "see the files the assistant changed", cmd_changes, anytime=True),
    Command("memory", "read or delete what the assistant remembers of the project", cmd_memory, anytime=True),
    Command("debug", "show or hide each step of the agents", cmd_debug, anytime=True),
    Command("files", "show or hide the files of the project", cmd_files, anytime=True),
    Command("edit", "open a file in the editor", cmd_edit, edit_options, anytime=True),
    Command("focus", "show only the conversation, or everything again", cmd_focus, anytime=True),
    Command("terminal", "show or hide a pane with your shell", cmd_terminal, anytime=True),
    Command("settings", "turn on and off what the screen shows", cmd_settings),
    Command("theme", "switch the theme (with preview)", cmd_theme),
    Command("tokens", "show token usage", cmd_tokens),
    Command("exit", "quit the chat", cmd_exit, anytime=True),
)
BY_NAME = {c.name: c for c in COMMANDS}
COMMANDS_BY_NAME = tuple((c.name, c) for c in COMMANDS)  # (name, command): what the menu matches against
ANYTIME = tuple((name, c) for name, c in COMMANDS_BY_NAME if c.anytime)


# ---------------------------------------------------------------- / and @ popup


@dataclass(frozen=True)
class MenuItem:
    label: str
    help: str
    command: Command | None = None
    value: str | None = None  # None: the command itself; str: one of its options
    file: str | None = None  # mention: file to insert in place of "@..."


def menu_items(m: Chat) -> list[MenuItem]:
    """Popup items, derived from the text: "/mo" filters commands, "/model " lists options, "@rea" lists files."""
    if m.menu < 0 or (m.busy and not m.draft.value.startswith("/")):
        return []
    mention = mention_at_cursor(m.draft.value, m.draft.cursor)
    if mention:
        return [MenuItem(f"@{f}", "", file=f) for f in match_files(m.root, mention.group(1))[:50]]
    if not m.draft.value.startswith("/"):
        return []
    name, sep, arg = m.draft.value[1:].partition(" ")
    if not sep:
        commands = ANYTIME if m.busy else COMMANDS_BY_NAME
        return [MenuItem(f"/{c.name}", c.help, c) for _, c in fuzzy_filter(name.lower(), commands)]
    cmd = BY_NAME.get(name)
    if cmd is None or cmd.options is None or m.busy:
        return []
    return [MenuItem(v, d, cmd, v) for v, d in fuzzy_filter(arg.strip(), list(cmd.options(m)))]


def menu_query(m: Chat) -> str:
    """The part of the text the dropdown rows are matched against (highlighted in each row)."""
    mention = mention_at_cursor(m.draft.value, m.draft.cursor)
    if mention:
        return f"@{mention.group(1)}"
    _name, sep, arg = m.draft.value.partition(" ")
    return arg.strip() if sep else m.draft.value


def pick_option(m: Chat, cmd: Command):
    """Dialog with the options of a command (/model, /permissions, /thinking): type to filter, enter picks."""
    return fx.find([(v, v, about) for v, about in cmd.options(m)], title=f"/{cmd.name}", on_pick=cmd.run)


def run_command(m: Chat):
    """Enter with text starting with "/": run the marked item or the typed command."""
    items = menu_items(m)
    name, _, arg = m.draft.value[1:].partition(" ")
    cleared = m.set(draft=m.draft.clear(), menu=0)
    if items:
        item = items[min(m.menu, len(items) - 1)]
        if item.value is None and item.command.options is not None and not arg:
            return cleared, pick_option(m, item.command)  # a command with options opens a picker
        return item.command.run(cleared, item.value or arg.strip())
    cmd = BY_NAME.get(name)
    if cmd is None:
        return cleared.add(Entry("error", f"unknown command: /{name} (see /help)"))
    if m.busy and not cmd.anytime:
        return m, fx.toast(f"/{name} waits for the answer to end (esc stops it)", "warning")
    return cmd.run(cleared, arg.strip())


def complete(m: Chat) -> Chat:
    """Tab: complete the marked command, option or file."""
    items = menu_items(m)
    if not items:
        return m
    item = items[min(m.menu, len(items) - 1)]
    if item.file is not None:
        start = mention_at_cursor(m.draft.value, m.draft.cursor).start(1) - 1  # position of the "@"
        text, cursor = m.draft.value, m.draft.cursor
        head = text[:start] + f"@{item.file} "
        return m.set(draft=m.draft.set_text(head + text[cursor:].lstrip(), len(head)), menu=0)
    draft = f"/{item.command.name} " + (item.value or "")
    if item.value is None and item.command.options is None:
        draft = draft.rstrip()
    return m.set(draft=m.draft.set_text(draft), menu=0)


def on_menu_key(m: Chat, key: Key, items: list[MenuItem]):
    match key.name:
        case "up":
            return m.set(menu=(m.menu - 1) % len(items))
        case "down":
            return m.set(menu=(m.menu + 1) % len(items))
        case "tab":
            return complete(m)
        case "enter" if items[0].file is not None:
            return complete(m)
        case "esc" if items[0].file is not None:
            return m.set(menu=-1)  # closes the file popup without erasing the text
        case "esc":
            return m.set(draft=m.draft.clear(), menu=0)
    return None
