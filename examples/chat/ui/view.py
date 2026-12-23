"""The chat screen: header, conversation, side panel, text field, popup and footer."""

from __future__ import annotations

import time
from functools import partial
from operator import itemgetter

from tuitela import (
    Autocomplete,
    Box,
    Clickable,
    Code,
    Col,
    Collapsible,
    Dock,
    Fit,
    Footer,
    Header,
    Markdown,
    Panel,
    Progress,
    Row,
    Spacer,
    Spinner,
    Text,
    Viewport,
    each,
    markup,
)
from tuitela.widget import Copies, Node
from tuitela.widgets.terminal import Terminal

from .bench.view import bench_view
from .chat_list import chat_list
from .chats import cmd_chats, summary
from .commands import (
    cmd_rename,
    edited,
    menu_items,
    menu_query,
    next_mode,
    terminal_closed,
    toggle_entry,
    toggle_raw,
    toggle_section,
)
from .config import (
    BULLET,
    COPY_ICON,
    FILES_KEY,
    FOCUS_KEY,
    ICON_ROOM,
    LOGO,
    MENU_ROWS,
    NO_KEY,
    PENCIL,
    RAW_ICON,
    RESULT,
    TERMINAL_KEY,
    TERMINAL_ROWS,
    THINK_PREVIEW,
)
from .intro import intro_view
from .mentions import MENTIONED
from .state import Chat, Entry, counted
from .tasks import running_summary, task_row
from .tool_text import arguments, plain_args

FOOTER_KEYS = (("enter", "send"), ("/", "commands"), ("@", "file"), ("?", "help"), ("ctrl+c", "quit"),
               ("ctrl+t", "theme"), ("shift+tab", "mode"), ("f2", "settings"), ("ctrl+n", "new chat"),
               ("ctrl+g", "chats"), (FILES_KEY, "files"), ("f3", "terminal"), (FOCUS_KEY, "focus"),
               ("ctrl+b", "panel"), ("pgup/pgdn", "scroll"))  # esc: the line of a running answer shows it
SIDEBAR_WIDTH = 36
ALL_FROM = 130  # columns from which the list of chats fits beside the conversation and the side panel
BESIDE_FROM = 110  # columns from which the files fit beside the conversation; under it they take its place
FOCUS_WIDTH = 100  # columns of the conversation in focus mode, in the middle of a wider terminal
TALK_SHARE, BENCH_SHARE = 2, 3  # how the conversation and the files share the width
WIDE_FROM = 90  # columns (inside the margins) from which the header tells more and the side panel shows
CONTEXT_WARN = 0.8  # fraction of the window from which the bar changes color
MODE_COLORS = {"read-only": "$success", "auto": "$warning", "full": "$error"}
HIDDEN_BY = {"thinking": "thinking", "tool": "tools", "read": "tools"}  # message role: the preference that hides it
SEP = ("  │  ", "$border")
STEPS = ("thinking", "tool", "read")  # agent steps: in compact mode they have no blank line between them


def welcome(m: Chat):
    with Panel(border_style="$secondary", padding=(0, 1), width=80):
        yield markup(f"[bold $secondary]{LOGO}[/] Welcome to [bold]tuitela chat[/]!")
        yield Text("")
        yield markup("  [$muted]type[/] / [$muted]for commands and[/] ? [$muted]for help")
        if not m.prefs.header:  # without the header, the state shows here
            yield Text(f"  model: {m.model_name} · thinking: {m.effort} · permissions: {m.mode}", style="$muted")
        yield Text(f"  folder: {m.root}", style="$muted")
        if not m.ready:
            yield Text(f"  {NO_KEY}", style="$warning")


def thinking_view(e: Entry, i: int, live: bool):
    """While thinking: the last lines. Afterwards: collapsed; a click (or ctrl+o for the latest) opens it."""
    lines = e.text.strip().split("\n")
    if live:
        body = Text("\n".join(lines[-THINK_PREVIEW:]), style="italic $muted")
        return Collapsible(Text("Thinking…", style="italic $muted"), body, open=True)
    summary = f"{counted(len(lines), 'line')} · click to view"
    return Collapsible(Text("Thinking", style="italic $muted"), Text(e.text.strip(), style="italic $muted"),
                       open=e.open, summary=summary, on_toggle=toggle_entry, value=i, focusable=False,
                       id=("entry", i))


def user_view(e: Entry):
    parts, pos = [("> ", "$muted")], 0
    for mt in MENTIONED.finditer(e.text):
        parts += [e.text[pos : mt.start()], (mt.group(0), "$secondary")]
        pos = mt.end()
    return Box(Text(*parts, e.text[pos:]), style="on $surface", padding=(0, 1))


def bullet(color: str, i: int):
    """The bullet of a message; clicking it shows the content as received (the "raw" link says so)."""
    return Col(Clickable(Text(f"{BULLET} ", style=color), on_click=toggle_raw, value=i))  # one row tall


def icon(symbol: str, tip: str, *, on: bool = False, **click):
    """A one-character button: muted, lit while active; the App lights it under the mouse and shows `tip`.
    `click`: what a `Clickable` takes (on_click, value, key)."""
    button = Clickable(Text(symbol, style="bold $primary" if on else "$muted", wrap=False), tip=tip, **click)
    return Col(button)  # one row tall: in a row it would stretch, and the whole side of the answer would be the button


def raw_icon(e: Entry, i: int, tip: str = "click to view raw (ctrl+r)"):
    """Next to the bullet: switches between the formatted answer and the content as received."""
    tip = "click to view the formatted answer" if e.raw else tip
    return icon(RAW_ICON, tip, on=e.raw, on_click=toggle_raw, value=i, key=("raw", i))


def raw_box(text: str):
    """Content exactly as received: no markdown, numbered lines."""
    title = Text(f"raw · {len(text):,} chars", style="$muted")
    return Box(Col(title, Code(text, None, line_numbers=True)), style="on $surface", padding=(0, 1), grow=1)


def full_call(e: Entry) -> str:
    """A tool call as it was: every argument whole, then the result."""
    args = e.detail.split("\n")[0]
    given = arguments(args)
    lines = [args] if given is None else [f"{name}: {value}" for name, value in given.items()]
    return "\n".join([*lines, "", e.received] if e.received else lines)


def tool_view(e: Entry, i: int):
    with Row():
        yield bullet("$success", i)
        if e.received:
            yield raw_icon(e, i, "click to view the full call and result")
            yield Text(" ")
        yield Text((e.text, "bold"), (f"({plain_args(e.detail.split(chr(10))[0])})", "$muted"))
    if e.raw:
        with Row():
            yield Text("  ")
            yield raw_box(full_call(e))
        return
    for result in e.detail.split("\n")[1:]:
        if result:
            yield Text((f"  {RESULT} ", "$muted"), (result, "$muted"))


def entry_view(e: Entry, i: int = 0, live: bool = False, markdown: bool = True):
    match e.role:
        case "user":
            return user_view(e)
        case "thinking":
            return thinking_view(e, i, live)
        case "read":
            return Text((f"{BULLET} ", "$success"), ("Read ", "bold"), (e.text, "$secondary"),
                        (f"  ({e.detail})", "$muted"))
        case "assistant":
            content = raw_box(e.text) if e.raw else body(e.text, markdown)
            if live:
                return Row(bullet("$fg", i), content)
            copied = Copies(e.text, "answer copied to the clipboard", "click to copy this answer")
            copy_icon = Col(Text(COPY_ICON, style="$muted", id=copied, wrap=False))  # the App copies on a click
            return Row(bullet("$fg", i), raw_icon(e, i), Text(" "), content, Text(" "), copy_icon, Text(ICON_ROOM))
        case "peer":
            return Box(Col(Text(("from ", "$muted"), (e.detail, "$secondary")), body(e.text, markdown)),
                       style="on $surface", padding=(0, 1))
        case "info":
            return Row(Text(f"  {RESULT} ", style="$muted"), body(e.text, markdown))
        case "tool":
            return tool_view(e, i)
        case _:
            return Text((f"{BULLET} ", "$error"), (e.text, "$error"))


def body(text: str, markdown: bool):
    return Markdown(text, copy=True, grow=1) if markdown else Text(text, grow=1)


def mode_badge(m: Chat):
    color = MODE_COLORS.get(m.mode, "$muted")
    badge = Text(("● ", color), (m.mode, f"bold {color}"), wrap=False)
    return Clickable(badge, on_click=next_mode if m.idle else None, key="mode",
                     tip="permission mode: click or shift+tab to switch")


def header(m: Chat, wide: bool):
    """Top: where you are on the left; on the right, what is in effect: mode, thinking and model."""
    thinking = (SEP, ("thinking ", "$muted"), m.effort) if wide else ()
    model = m.model_name.rpartition("/")[2]  # without the provider, which /model shows
    right = Row(mode_badge(m), Text(*thinking, SEP, (model, "$muted"), wrap=False))
    return Header(f"{LOGO} tuitela chat", m.root.name, right=right, busy=m.busy, clock=True if wide else "%H:%M")


def fact(label: str, value: str) -> Text:
    return Text((f"{label} ", "$muted"), value, wrap=False)


def side_section(m: Chat, name: str, summary: str, *lines):
    """Panel section that opens and closes with a click on its title."""
    return Collapsible(Text(name, style="bold"), *lines, open=name not in m.closed, summary=summary,
                       on_toggle=toggle_section, value=name, focusable=False, id=("side", name))


def context_section(m: Chat):
    """How much of the model's window the conversation takes, the tokens spent and the cost."""
    window = m.limits.get(m.model_name, (0, 0.0, 0.0))[0]
    used = f"{m.context:,} tokens"
    lines = [Text(used, style="$muted")]
    if window:
        ratio = m.context / window
        lines = [Text((f"{ratio:.0%} used", "bold"), (f"  {compact(m.context)} / {compact(window)}", "$muted")),
                 Progress(ratio, style="$warning" if ratio > CONTEXT_WARN else "$primary", grow=1)]
    i, o = m.tokens
    lines += [fact("↑ input", f"{i:,}"), fact("↓ output", f"{o:,}"), fact("spent", f"${m.cost:.2f}"),
              fact("messages", str(sum(e.role == "user" for e in m.entries)))]
    return side_section(m, "Context", used, *lines)


def compact(n: int) -> str:
    """330300 -> 330.3K, 1000000 -> 1M."""
    for size, unit in ((1_000_000, "M"), (1_000, "K")):
        if n >= size:
            return f"{n / size:.1f}".removesuffix(".0") + unit
    return str(n)


def sidebar(m: Chat):
    """Side panel: conversation name (click to rename), environment, context, files and tools.
    Sections collapse with a click, so long lists do not take over the panel."""
    files = list(dict.fromkeys(e.text for e in m.entries if e.role == "read"))
    tools: dict[str, int] = {}
    for e in m.entries:
        if e.role == "tool":
            tools[e.text] = tools.get(e.text, 0) + 1
    none = Text("none yet", style="$muted")
    with Box(style="on $surface", padding=(1, 2), width=SIDEBAR_WIDTH, grow=1), Col(gap=1):
        with Col():
            yield Clickable(Row(Text(m.name, style="bold", wrap=False, grow=1), Text(f" {PENCIL}", style="$muted")),
                            on_click=cmd_rename, key="title", tip="click to rename the conversation (/rename)")
            yield fact("folder", m.root.name)
            if m.branch:
                yield fact("branch", m.branch)
            yield fact("session", m.session or "—")
        yield context_section(m)
        if m.tasks:
            yield side_section(m, "Tasks", running_summary(m), *(task_row(t) for t in reversed(m.tasks)))
        yield side_section(m, "Files", str(len(files)),
                           *([Text(f, style="$secondary", wrap=False) for f in files] or [none]))
        yield side_section(m, "Tools", counted(sum(tools.values()), "call"),
                           *([fact(f"{n}×", name) for name, n in tools.items()] or [none]))
        yield Spacer()
        yield Text(str(m.root), style="$muted", wrap=False)


def status(m: Chat):
    secs = time.monotonic() - m.started  # the spinner draws again on its own, so the seconds go on
    with Row():
        yield Spinner()
        yield Text(f" {'Waiting for you…' if m.asks else 'Thinking…'} ", style="$secondary")
        beside = f"{counted(len(m.running_tasks), 'task')} running (/tasks) · " if m.running_tasks else ""
        yield Text(f"({secs:.0f}s · {beside}esc to stop)", style="$muted")


def prompt_field(m: Chat):
    """The text field. While typing "/" or "@", the suggestions float next to it (the lib's Autocomplete)."""
    items = menu_items(m)
    rows = [(i.label, i.help) for i in items]
    return Autocomplete(m.draft, suggestions=rows, index=min(m.menu, max(0, len(rows) - 1)), query=menu_query(m),
                        placeholder="ask something…", on_change=edited, keeps=("tab",), max_rows=MENU_ROWS,
                        columns=True, id="menu", grow=1)


def terminal_pane(m: Chat):
    """Your shell under the conversation while it is open (f3 hides it and gives the keys back). Only you see
    and type in it: the assistant has no access to the pane."""
    back = f"{TERMINAL_KEY} back to the chat"
    with Panel(title=m.term.title or "terminal", subtitle=back, padding=0, height=TERMINAL_ROWS):
        yield Terminal(m.term, on_exit=terminal_closed, value=m.number)


def log(m: Chat):
    """The welcome card and the messages, each with a blank line before it. In compact mode only the agent steps
    (thinking, tools, files read) stay together; prompts and answers remain apart. `each` builds a message again
    only when it changed, so a long conversation costs little per frame."""
    yield from welcome(m)
    last = len(m.entries) - 1
    shown: list = []
    before = None
    for i, e in enumerate(m.entries):
        if not getattr(m.prefs, HIDDEN_BY.get(e.role, ""), True):
            continue
        glued = m.prefs.compact and before in STEPS and e.role in STEPS
        shown.append((i, e, m.busy and i == last, not glued))
        before = e.role
    yield from each(shown, message, m.prefs.markdown, key=itemgetter(0))


def message(shown: tuple[int, Entry, bool, bool], markdown: bool):
    """One message: (index, entry, live, blank line before it)."""
    i, e, live, gap = shown
    node = entry_view(e, i, live, markdown)
    return Col(Text(""), node) if gap else node


def view(m: Chat):
    if m.playing_intro:
        yield from intro_view()
        return
    talk = Viewport(log(m), m.scroll, anchor="bottom", selectable=True, grow=TALK_SHARE)
    with Box(padding=(1, 2), grow=1):
        if m.focused:
            yield Fit({0: partial(focus, m, talk), FOCUS_WIDTH: partial(focus, m, talk, True)})
        else:
            yield Fit({0: partial(screen, m, talk), WIDE_FROM: partial(screen, m, talk, wide=True),
                       BESIDE_FROM: partial(screen, m, talk, wide=True, beside=True),
                       ALL_FROM: partial(screen, m, talk, wide=True, beside=True, chats=m.prefs.chats)})


def focus(m: Chat, talk: Node, room: bool = False):
    """Focus mode: the conversation and the field, in a column that is easy to read. The permissions stay in sight."""
    note = f"{m.mode} · {FOCUS_KEY} ends focus"
    if m.bench_shown or not room:
        yield Col(*middle(m, talk, beside=room, summed=False, note=note), gap=1, grow=1)
        return
    with Row(grow=1):
        yield Spacer()
        yield Col(*middle(m, talk, summed=False, note=note), gap=1, width=FOCUS_WIDTH)
        yield Spacer()


def screen(m: Chat, talk: Node, *, wide: bool = False, beside: bool = False, chats: bool = False):
    """The conversation, with the side panel when it is on and the terminal is wide enough for it. Without the
    panel, which has the tokens, the footer shows them. The files take the room of the panel and of the list."""
    side = wide and m.prefs.sidebar and not m.bench_shown
    chats = chats and not m.bench_shown
    i, o = m.tokens
    footer = Footer(FOOTER_KEYS, f"↑ {compact(i)} ↓ {compact(o)}" if (i or o) and not side else None)
    top = header(m, wide) if m.prefs.header else None
    with Dock(top=top, left=chat_list(m) if chats else None, right=sidebar(m) if side else None,
              bottom=footer, gap=1, grow=1), Col(gap=1):
        yield from middle(m, talk, beside=beside, summed=not chats)


def middle(m: Chat, talk: Node, *, beside: bool = False, summed: bool = True, note: str = ""):
    """What is said, the files when they are open, and the field."""
    if m.others and summed:
        yield Clickable(Text(summary(m), style="$secondary", wrap=False), on_click=cmd_chats, key="chats",
                        tip="go to another chat (ctrl+g, alt+↑/↓)")
    if not m.bench_shown:
        yield talk
    elif beside:
        yield Row(talk, Col(*bench_view(m), grow=BENCH_SHARE), gap=2, grow=1)
    else:
        yield Col(*bench_view(m), grow=1)
    if m.busy:
        yield from status(m)
    if m.term_open and m.term is not None:
        yield from terminal_pane(m)
    yield Panel(Row(Text("> ", style="$muted"), prompt_field(m)), subtitle=note, border_style="$border",
                padding=(0, 1))
