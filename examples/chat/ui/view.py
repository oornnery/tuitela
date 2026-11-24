"""The chat screen: header, conversation, side panel, text field, popup and footer."""

from __future__ import annotations

import time

from tuitela import (
    Autocomplete,
    Box,
    Code,
    Collapsible,
    Footer,
    Header,
    Markdown,
    Panel,
    Progress,
    Spinner,
    Text,
    Tooltip,
    Viewport,
    col,
    markup,
    row,
    spacer,
)
from tuitela.widgets.terminal import Terminal

from ..agent.config import BRANCH, ROOT
from .commands import edited, menu_items, menu_query, terminal_closed
from .config import (
    BULLET,
    COPY_ICON,
    ICON_ROOM,
    LOGO,
    MENU_ROWS,
    PENCIL,
    RAW_ICON,
    RESULT,
    TERMINAL_KEY,
    TERMINAL_ROWS,
    THINK_PREVIEW,
)
from .intro import intro_view
from .mentions import MENTIONED
from .state import Chat, Entry

FOOTER_KEYS = (("enter", "send"), ("esc", "stop"), ("/", "commands"), ("@", "file"), ("?", "help"),
               ("ctrl+t", "theme"), ("ctrl+c", "quit"), ("shift+tab", "mode"), ("f2", "settings"),
               ("f3", "terminal"), ("ctrl+b", "panel"), ("pgup/pgdn", "scroll"))
SIDEBAR_WIDTH = 36
CONTEXT_WARN = 0.8  # fraction of the window from which the bar changes color
MODE_COLORS = {"read-only": "$success", "auto": "$warning", "full": "$error"}
HIDDEN_BY = {"thinking": "thinking", "tool": "tools", "read": "tools"}  # message role: the preference that hides it
SEP = ("  │  ", "$border")
STEPS = ("thinking", "tool", "read")  # agent steps: in compact mode they have no blank line between them
MENU_WIDTH = 80  # widest the / and @ dropdown gets
MENU_PADDING = 6  # margins plus the gap between the label and its description


def welcome(m: Chat):
    return Panel(
        markup(f"[bold $secondary]{LOGO}[/] Welcome to [bold]tuitela chat[/]!"),
        Text(""),
        markup("  [$muted]type[/] / [$muted]for commands and[/] ? [$muted]for help"),
        *([] if m.prefs.header else  # without the header, the state shows here
          [Text(f"  model: {m.model_name} · thinking: {m.effort} · permissions: {m.mode}", style="$muted")]),
        Text(f"  folder: {ROOT}", style="$muted"),
        border_style="$secondary",
        padding=(0, 1),
        width=80,
    )


def thinking_view(e: Entry, i: int, live: bool):
    """While thinking: the last lines. Afterwards: collapsed; a click (or ctrl+o for the latest) opens it."""
    lines = e.text.strip().split("\n")
    if live:
        body = Text("\n".join(lines[-THINK_PREVIEW:]), style="italic $muted")
        return Collapsible(Text("Thinking…", style="italic $muted"), body, open=True)
    return Collapsible(Text("Thinking", style="italic $muted"), Text(e.text.strip(), style="italic $muted"),
                       open=e.open, summary=f"{len(lines)} lines · click to view", id=("entry", i))


def user_view(e: Entry):
    parts, pos = [("> ", "$muted")], 0
    for mt in MENTIONED.finditer(e.text):
        parts += [e.text[pos : mt.start()], (mt.group(0), "$secondary")]
        pos = mt.end()
    return Box(Text(*parts, e.text[pos:]), style="on $surface", padding=(0, 1))


def tip(node, text: str, hover) -> Tooltip:
    """The node with a tooltip that shows while the mouse is over it (the node needs an `id`)."""
    return Tooltip(node, text, show=hover is not None and hover == node.id)


def bullet(color: str, i: int):
    """The bullet of a message; clicking it shows the content as received (the "raw" link says so)."""
    return col(Text(f"{BULLET} ", style=color, id=("raw", i)))  # one row tall, like the icons


def icon(symbol: str, target, hover, text: str, on: bool = False):
    """A one-character button with a tooltip: muted, highlighted under the mouse or while active."""
    lit = on or hover == target
    button = tip(Text(symbol, style="bold $primary" if lit else "$muted", id=target, wrap=False), text, hover)
    return col(button)  # one row tall: in a row it would stretch, and the whole side of the answer would be the button


def raw_icon(e: Entry, i: int, hover):
    """Next to the bullet: switches between the formatted answer and the content as received."""
    text = "click to view the formatted answer" if e.raw else "click to view raw (ctrl+r)"
    return icon(RAW_ICON, ("raw", i), hover, text, on=e.raw)


def raw_box(text: str):
    """Content exactly as received: no markdown, numbered lines."""
    title = Text(f"raw · {len(text):,} chars", style="$muted")
    return Box(col(title, Code(text, None, line_numbers=True)), style="on $surface", padding=(0, 1), grow=1)


def tool_view(e: Entry, i: int, hover=None):
    more = ([icon(RAW_ICON, ("raw", i), hover, "click to view the full result", on=e.raw), Text(" ")]
            if e.received else [])
    call = row(bullet("$success", i), *more, Text((e.text, "bold"), (f"({e.detail.split(chr(10))[0]})", "$muted")))
    results = [r for r in e.detail.split("\n")[1:] if r]
    if e.raw and e.received:
        return col(call, row(Text("  "), raw_box(e.received)))
    if not results:
        return call
    return col(call, *(Text((f"  {RESULT} ", "$muted"), (r, "$muted")) for r in results))


def entry_view(e: Entry, i: int = 0, live: bool = False, markdown: bool = True, hover=None):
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
                return row(bullet("$fg", i), content)
            copy_icon = icon(COPY_ICON, ("copy", i), hover, "click to copy this answer")
            return row(bullet("$fg", i), raw_icon(e, i, hover), Text(" "), content, Text(" "), copy_icon,
                       Text(ICON_ROOM))
        case "info":
            return row(Text(f"  {RESULT} ", style="$muted"), body(e.text, markdown))
        case "tool":
            return tool_view(e, i, hover)
        case _:
            return Text((f"{BULLET} ", "$error"), (e.text, "$error"))


def body(text: str, markdown: bool):
    return Markdown(text, copy=True, grow=1) if markdown else Text(text, grow=1)


def mode_badge(m: Chat):
    color = MODE_COLORS.get(m.mode, "$muted")
    badge = Text(("● ", color), (m.mode, f"bold {color}"), wrap=False, id="mode")
    return tip(badge, "permission mode: click or shift+tab to switch", m.hover)


def header(m: Chat):
    """Top: where you are on the left; on the right, what is in effect: mode, thinking, model and context."""
    i, o = m.tokens
    rest = Text(SEP, ("thinking ", "$muted"), m.effort, SEP, (m.model_name, "$muted"), SEP,
                (f"↑ {i} ↓ {o}", "$muted"), wrap=False)
    right = row(mode_badge(m), rest)
    return Header(f"{LOGO} tuitela chat", ROOT.name, right=right, busy=m.busy, clock=True)


def fact(label: str, value: str) -> Text:
    return Text((f"{label} ", "$muted"), value, wrap=False)


def side_section(m: Chat, name: str, summary: str, *lines):
    """Panel section that opens and closes with a click on its title."""
    return Collapsible(Text(name, style="bold"), *lines, open=name not in m.closed, summary=summary,
                       id=("side", name))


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
    env = [fact("folder", ROOT.name), *([fact("branch", BRANCH)] if BRANCH else []), fact("session", m.session or "—")]
    pencil = Text(f" {PENCIL}", style="bold $primary" if m.hover == "title" else "$muted")  # lit like the icons
    name = tip(row(Text(m.name, style="bold", wrap=False, grow=1), pencil, id="title"),
               "click to rename the conversation (/rename)", m.hover)
    return Box(col(
        col(name, *env),
        context_section(m),
        side_section(m, "Files", str(len(files)),
                     *([Text(f, style="$secondary", wrap=False) for f in files] or [none])),
        side_section(m, "Tools", f"{sum(tools.values())} calls",
                     *([fact(f"{n}×", name) for name, n in tools.items()] or [none])),
        spacer(),
        Text(str(ROOT), style="$muted", wrap=False),
        gap=1,
    ), style="on $surface", padding=(1, 2), width=SIDEBAR_WIDTH)


def status(m: Chat):
    if not m.busy:
        return None
    secs = time.monotonic() - m.started  # the spinner draws again on its own, so the seconds go on
    doing = "Waiting for you…" if m.asks else "Thinking…"
    return row(
        Spinner(),
        Text(f" {doing} ", style="$secondary"),
        Text(f"({secs:.0f}s · esc to stop)", style="$muted"),
    )


def prompt_field(m: Chat):
    """The text field. While typing "/" or "@", the suggestions float next to it (the lib's Autocomplete)."""
    items = menu_items(m)
    rows = [(i.label, i.help) for i in items]
    width = min(MENU_WIDTH, max((len(a) + len(b) for a, b in rows), default=0) + MENU_PADDING)
    return Autocomplete(m.draft, suggestions=rows, index=min(m.menu, max(0, len(rows) - 1)), query=menu_query(m),
                        placeholder="ask something…", on_change=edited, keeps=("tab",), max_rows=MENU_ROWS,
                        dropdown_width=width, id="menu", grow=1)


def terminal_pane(m: Chat):
    """Your shell under the conversation while it is open (f3 hides it and gives the keys back). Only you see
    and type in it: the assistant has no access to the pane."""
    if not m.term_open or m.term is None:
        return None
    title = f"{m.term.title or 'terminal'} · {TERMINAL_KEY} back to the chat"
    return Panel(Terminal(m.term, on_exit=terminal_closed), title=title, padding=0, height=TERMINAL_ROWS)


def spaced(m: Chat, last: int) -> list:
    """The messages with a blank line between them. In compact mode only the agent steps
    (thinking, tools, files read) stay together; prompts and answers remain apart."""
    out: list = []
    before = None
    for i, e in enumerate(m.entries):
        if not getattr(m.prefs, HIDDEN_BY.get(e.role, ""), True):
            continue
        glued = m.prefs.compact and before in STEPS and e.role in STEPS
        if not glued:
            out.append(Text(""))
        out.append(entry_view(e, i, live=m.busy and i == last, markdown=m.prefs.markdown, hover=m.hover))
        before = e.role
    return out


def view(m: Chat):
    if m.playing_intro:
        return intro_view()
    last = len(m.entries) - 1
    log = Viewport(col(welcome(m), *spaced(m, last)), m.scroll, anchor="bottom", selectable=True, grow=1)
    prompt = Panel(
        row(Text("> ", style="$muted"), prompt_field(m)),
        border_style="$border",
        padding=(0, 1),
    )
    chat = col(*(p for p in (log, status(m), terminal_pane(m), prompt) if p is not None), gap=1, grow=1)
    body = row(chat, sidebar(m), gap=1, grow=1) if m.prefs.sidebar else chat
    i, o = m.tokens
    footer = Footer(FOOTER_KEYS, f"↑ {i} ↓ {o} tokens" if (i or o) and not m.prefs.header else None)
    main = Box(col(*(p for p in (header(m) if m.prefs.header else None, body, footer) if p is not None), gap=1),
               padding=(1, 2))
    return main
