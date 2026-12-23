"""Chat state."""

from __future__ import annotations

from dataclasses import field
from typing import Any

from tuitela import Field, Model

from ..agent.config import MODEL, MODELS


def counted(n: int, noun: str) -> str:
    """"1 line", "2 lines", "1,200 lines"."""
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


class Entry(Model):
    role: str  # user, assistant, thinking, tool, read, info, error
    text: str
    detail: str = ""
    open: bool = False  # thinking open (click the header or ctrl+o)
    raw: bool = False  # show the content exactly as received (click the bullet or ctrl+r)
    received: str = ""  # full content received, when the screen shows only a summary (tool results)
    call: str = ""  # id of a tool call, which its result names


class Prefs(Model):
    """What the screen shows; changed in /settings (f2) and saved between conversations."""

    markdown: bool = True  # format the answers (off: plain text)
    thinking: bool = True  # show the model's thinking
    tools: bool = True  # show tool calls and files read
    header: bool = True  # header at the top: folder, mode, thinking, model and tokens
    sidebar: bool = True  # side panel: session, files and tools
    intro: bool = True  # pixel animation when the chat opens
    compact: bool = False  # agent steps without a blank line between them


class Chat(Model):
    model: Any = MODEL  # OpenRouter name, or a ready Model (e.g. TestModel in tests)
    api_key: str | None = field(default=None, repr=False)
    models: tuple[tuple[str, str], ...] = MODELS  # replaced by the list from the API when it arrives
    effort: str = "low"  # thinking: off, low, medium, high
    mode: str = "read-only"  # harness Permissions: read-only, auto or full
    prefs: Prefs = Prefs()
    # what was allowed with "don't ask again"; the harness stores and checks this set
    remembered: Any = field(default_factory=set, compare=False, repr=False)
    asks: tuple = ()  # open requests from the agent: ((id, Ask), ...)
    ask_seq: int = 0
    # conversation
    entries: tuple[Entry, ...] = ()
    history: tuple = ()
    session: str = ""
    title: str = ""  # name given to the conversation (/rename); empty shows the first prompt
    tokens: tuple[int, int] = (0, 0)
    context: int = 0  # tokens the conversation takes in the model's window
    cost: float = 0.0  # dollars spent in this conversation
    limits: Any = field(default_factory=dict)  # model -> (window, input price, output price), from the API
    term: Any = None  # TerminalState of the shell pane; None until it is first opened
    term_open: bool = False  # the pane is showing
    closed: frozenset = frozenset()  # collapsed side panel sections
    # text field, menu and prompt history
    draft: Field = Field()
    menu: int = 0  # item marked in the popup; -1 closes the file popup
    prompts: tuple[str, ...] = ()
    hist_pos: int = -1
    # run
    busy: bool = False
    run: int = 0
    token: Any = None
    started: float = 0.0  # time.monotonic() when the answer started (the status line counts the seconds)
    scroll: int = 0
    intro: bool = False  # the opening animation is playing (True at startup)

    @property
    def model_name(self) -> str:
        return self.model if isinstance(self.model, str) else type(self.model).__name__

    @property
    def ready(self) -> bool:
        """Can we chat? An OpenRouter name needs a key; a ready Model does not."""
        return bool(self.api_key) or not isinstance(self.model, str)

    @property
    def playing_intro(self) -> bool:
        return self.prefs.intro and self.intro

    @property
    def idle(self) -> bool:
        """Not answering: the commands that change the conversation are on."""
        return not self.busy

    @property
    def name(self) -> str:
        """Conversation name: the one given in /rename, otherwise the first prompt."""
        first = next((e.text for e in self.entries if e.role == "user"), "")
        return self.title or first.split("\n")[0] or "New conversation"

    def add(self, entry: Entry) -> Chat:
        return self.set(entries=self.entries + (entry,))

    def replace_last(self, entry: Entry) -> Chat:
        return self.set(entries=self.entries[:-1] + (entry,))
