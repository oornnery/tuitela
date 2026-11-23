"""Comandos com /, o popup de / e @, e os diálogos de ajuda, limpar e sair."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from tela import THEMES, Key, SetTheme, Setting, Text, alert, confirm, palette, pick_theme, prompt, send, settings

from ..agent.config import EFFORTS, MODES
from ..agent.store import list_sessions, new_session_id
from .mentions import match_files, mention_at_cursor
from .state import Chat, Entry

SHORTCUTS = (
    ("enter", "send the message"),
    ("esc", "stop the answer"),
    ("↑/↓", "previous prompts (empty field)"),
    ("pgup/pgdn", "scroll the conversation (or mouse wheel)"),
    ("/", "open the command menu"),
    ("@", "mention a file (sent with the message)"),
    ("ctrl+o", "open/close the latest thinking (click opens any)"),
    ("f2", "open settings (what is shown, permissions, thinking)"),
    ("shift+tab", "switch the permission mode"),
    ("ctrl+b", "show/hide the side panel"),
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


def _rows(title: str, pairs) -> list:
    width = max(len(k) for k, _ in pairs) + 3
    return [Text(title, style="bold"), *(Text((f"  {k}".ljust(width + 2), "bold $primary"), (d, "$muted"))
                                         for k, d in pairs)]


def help_dialog():
    return alert(*_rows("Commands", [(f"/{c.name}", c.help) for c in COMMANDS]), Text(""),
                 *_rows("Shortcuts", SHORTCUTS), title="Help", width=72)


def ask_exit(m: Chat):
    return m, confirm("Quit tela chat? The conversation stays saved in /resume.", title="Quit", yes="Quit",
                      danger=True, tag="exit", also=("ctrl+c",))


def cmd_clear(m: Chat, _arg: str):
    if not m.entries:
        return m
    return m, confirm("Delete all messages and the history sent to the model?", title="Clear conversation",
                      yes="Clear", danger=True, tag="clear")


def do_clear(m: Chat) -> Chat:
    return m.set(entries=(), history=(), tokens=(0, 0), context=0, cost=0.0, scroll=0, title="")


def cmd_new(m: Chat, _arg: str) -> Chat:
    return do_clear(m).set(session=new_session_id()).add(Entry("info", "new conversation"))


MAX_TITLE = 60


def cmd_rename(m: Chat, arg: str = ""):
    """/rename nome: dá um nome à conversa. Sem nome, abre um campo para digitar."""
    if not arg:
        return m, prompt("Conversation name", title="Rename", value=m.name, tag="rename")
    return m.set(title=arg.strip()[:MAX_TITLE])


def cmd_resume(m: Chat, _arg: str):
    sessions = list_sessions()  # lê só a pasta de conversas; rápido o bastante para o update
    if not sessions:
        return m.add(Entry("info", "no saved conversations yet"))
    return m, palette(sessions, title="Resume conversation", tag="resume")


def cmd_model(m: Chat, arg: str) -> Chat:
    if not arg:
        return m.add(Entry("info", f"current model: `{m.model_name}`"))
    return m.set(model=arg).add(Entry("info", f"model: `{arg}`"))


def cmd_theme(m: Chat, arg: str):
    if not arg:
        return m, pick_theme()
    if arg not in THEMES:
        return m.add(Entry("error", f"unknown theme: {arg}"))
    return m, send(SetTheme(arg))


PREFS = (  # (campo de Prefs, rótulo, ajuda)
    ("markdown", "Markdown", "format answers: headings, lists, tables and code"),
    ("thinking", "Show thinking", "show the model's thinking (collapsed, click to open)"),
    ("tools", "Show tools", "show tool calls and files read"),
    ("header", "Header", "folder, mode, thinking, model and tokens at the top"),
    ("sidebar", "Side panel", "session, files read and tools used (ctrl+b)"),
    ("compact", "Compact", "group the agent steps (thinking, tools); the rest stays apart"),
)


def cmd_settings(m: Chat, _arg: str = ""):
    items = [Setting(key, label, getattr(m.prefs, key), help=text) for key, label, text in PREFS]
    items += [
        Setting("mode", "Permissions", m.mode, options=tuple(dict(MODES)), help="when the assistant asks first"),
        Setting("effort", "Thinking", m.effort, options=tuple(dict(EFFORTS)), help="how much the model thinks first"),
    ]
    return m, settings(items, title="Settings", tag="settings")


def next_mode(m: Chat) -> Chat:
    """shift+tab: passa para o próximo modo de permissão."""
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
    return m.add(Entry("info", f"this conversation: **{i}** input tokens and **{o}** output tokens"))


def _mark(current: str, value: str) -> str:
    return "(current)" if value == current else ""


COMMANDS = (
    Command("help", "show the commands", lambda m, _a: (m, help_dialog())),
    Command("clear", "clear the conversation", cmd_clear),
    Command("new", "start a new conversation (the current one stays saved)", cmd_new),
    Command("resume", "resume a saved conversation", cmd_resume),
    Command("rename", "name the conversation", cmd_rename),
    Command("model", "switch the model (type to filter)", cmd_model,
            lambda m: [(name, f"{desc}  {_mark(m.model_name, name)}") for name, desc in m.models]),
    Command("permissions", "when to ask for permission (harness mode)", _choice("mode", MODES, "permissions"),
            lambda m: [(v, f"{d}  {_mark(m.mode, v)}") for v, d in MODES]),
    Command("thinking", "how much the model thinks", _choice("effort", EFFORTS, "thinking"),
            lambda m: [(v, f"{d}  {_mark(m.effort, v)}") for v, d in EFFORTS]),
    Command("settings", "turn on and off what the screen shows", cmd_settings),
    Command("theme", "switch the theme (with preview)", cmd_theme),
    Command("tokens", "show token usage", cmd_tokens),
    Command("exit", "quit the chat", lambda m, _a: ask_exit(m)),
)
BY_NAME = {c.name: c for c in COMMANDS}


# ---------------------------------------------------------------- popup de / e @


@dataclass(frozen=True)
class MenuItem:
    label: str
    help: str
    command: Command | None = None
    value: str | None = None  # None: o próprio comando; str: uma opção dele
    file: str | None = None  # menção: arquivo a inserir no lugar do "@..."


def menu_items(m: Chat) -> list[MenuItem]:
    """Itens do popup, derivados do texto: "/mo" filtra comandos, "/model " lista opções, "@rea" lista arquivos."""
    if m.busy or m.menu < 0:
        return []
    mention = mention_at_cursor(m.draft.value, m.draft.cursor)
    if mention:
        return [MenuItem(f"@{f}", "", file=f) for f in match_files(mention.group(1))[:50]]
    if not m.draft.value.startswith("/"):
        return []
    name, sep, arg = m.draft.value[1:].partition(" ")
    if not sep:
        return [MenuItem(f"/{c.name}", c.help, c) for c in COMMANDS if c.name.startswith(name.lower())]
    cmd = BY_NAME.get(name)
    if cmd is None or cmd.options is None:
        return []
    return [MenuItem(v, d, cmd, v) for v, d in cmd.options(m) if arg.strip().lower() in v.lower()]


def run_command(m: Chat):
    """Enter com o texto começando em "/": executa o item marcado ou o comando digitado."""
    items = menu_items(m)
    name, _, arg = m.draft.value[1:].partition(" ")
    cleared = m.set(draft=m.draft.clear(), menu=0)
    if items:
        item = items[min(m.menu, len(items) - 1)]
        if item.value is None and item.command.options is not None and not arg:
            return complete(m)  # abre o submenu de opções
        return item.command.run(cleared, item.value or arg.strip())
    cmd = BY_NAME.get(name)
    if cmd is None:
        return cleared.add(Entry("error", f"unknown command: /{name} (see /help)"))
    return cmd.run(cleared, arg.strip())


def complete(m: Chat) -> Chat:
    """Tab: completa o comando, a opção ou o arquivo marcado."""
    items = menu_items(m)
    if not items:
        return m
    item = items[min(m.menu, len(items) - 1)]
    if item.file is not None:
        start = mention_at_cursor(m.draft.value, m.draft.cursor).start(1) - 1  # posição do "@"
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
            return m.set(menu=-1)  # fecha o popup de arquivos sem apagar o texto
        case "esc":
            return m.set(draft=m.draft.clear(), menu=0)
    return None
