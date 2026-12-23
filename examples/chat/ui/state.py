"""Chat state."""

from __future__ import annotations

from dataclasses import field
from operator import attrgetter
from pathlib import Path
from typing import Any, TypeVar

from pydantic_ai_harness.planning import PlanItem

from tuitela import Field, ListState, Model

from ..agent.config import MODEL, MODELS, ROOT
from ..agent.mail import LocalPeerInbox

WORKING = "Working"
IDLE = "Idle"
NEEDS_INPUT = "Needs input"  # it asked for a permission or an answer, and waits
REVIEW = "Ready for review"  # it finished while you were elsewhere, or it changed files you have not looked at
FAILED = "Failed"

RUNNING, DONE, BROKEN, STOPPED = "running", "done", "failed", "stopped"  # of a task

T = TypeVar("T", bound="Talk")


def counted(n: int, noun: str) -> str:
    """"1 line", "2 lines", "1,200 lines"."""
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


class Entry(Model):
    role: str  # user, assistant, thinking, tool, read, peer (another chat wrote it), info, error
    text: str
    detail: str = ""
    open: bool = False  # thinking open (click the header or ctrl+o)
    raw: bool = False  # show the content exactly as received (click the bullet or ctrl+r)
    received: str = ""  # full content received, when the screen shows only a summary (tool results)
    call: str = ""  # id of a tool call, which its result names


class Edit(Model):
    """A file the agent changed in this conversation."""

    path: str
    diff: str = ""
    seen: bool = False


class Task(Model):
    """Work beside the answer: a sub-agent, or a command left running in the background."""

    id: str
    name: str  # the sub-agent; "command" for a command
    title: str  # what it was asked to do; the command line
    command: bool = False
    detached: bool = False  # the assistant does not wait for it
    state: str = RUNNING
    steps: tuple[str, ...] = ()  # the tools a sub-agent called
    output: str = ""  # its report; the end of what a command printed
    root: Path = ROOT
    started: float = 0.0  # time.monotonic()
    ended: float = 0.0


class Prefs(Model):
    """What the screen shows; changed in /settings (f2) and saved between conversations."""

    markdown: bool = True  # format the answers (off: plain text)
    thinking: bool = True  # show the model's thinking
    tools: bool = True  # show tool calls and files read
    header: bool = True  # header at the top: folder, mode, thinking, model and tokens
    sidebar: bool = True  # side panel: session, files and tools
    chats: bool = True  # list of open conversations at the left
    intro: bool = True  # pixel animation when the chat opens
    compact: bool = False  # agent steps without a blank line between them


class Talk(Model):
    """One conversation: its folder, its agent and what was said. `Chat` is the one on the screen."""

    number: int = 1  # names the conversation while the app is open
    root: Path = ROOT  # the project: the agent's tools work only inside it
    branch: str = ""
    instructions: str = ""  # the file of the project the agent follows (AGENTS.md or CLAUDE.md)
    notes: tuple[str, ...] = ()  # what the agent remembers of the project: the names of the notes
    model: Any = MODEL  # OpenRouter name, or a ready Model (e.g. TestModel in tests)
    effort: str = "low"  # thinking: off, low, medium, high
    mode: str = "read-only"  # harness Permissions: read-only, auto or full
    # what was allowed with "don't ask again"; the harness stores and checks this set
    remembered: Any = field(default_factory=set, compare=False, repr=False)
    asks: tuple = ()  # open requests from the agent: ((id, Ask), ...)
    entries: tuple[Entry, ...] = ()
    history: tuple = ()
    session: str = ""
    title: str = ""  # name given to the conversation (/rename); empty shows the first prompt
    tokens: tuple[int, int] = (0, 0)
    context: int = 0  # tokens the conversation takes in the model's window
    cost: float = 0.0  # dollars spent in this conversation
    edits: tuple[Edit, ...] = ()  # files the agent changed
    plan: tuple[PlanItem, ...] = ()  # the steps the agent wrote for itself
    trace: ListState = ListState()  # every step of the agents, for the debug pane
    tasks: tuple[Task, ...] = ()  # sub-agents and background commands
    inbox: Any = field(default_factory=LocalPeerInbox, compare=False, repr=False)  # what other conversations wrote
    woken: int = 0  # turns started by messages of other conversations since you last wrote
    draft: Field = Field()
    # run
    busy: bool = False
    run: int = 0  # no two conversations share a run: it says whose each message of an agent is
    term: Any = None  # TerminalState of the shell pane, in this folder; None until it is first opened
    term_open: bool = False  # the pane is showing
    token: Any = None
    team: Any = None  # DelegationTasks of the answer being written: it can stop one sub-agent
    started: float = 0.0  # time.monotonic() when the answer started (the status line counts the seconds)
    scroll: int = 0
    failed: bool = False  # the last turn ended in an error
    unseen: bool = False  # it finished while another conversation was on the screen

    @property
    def model_name(self) -> str:
        return self.model if isinstance(self.model, str) else type(self.model).__name__

    @property
    def idle(self) -> bool:
        """Not answering: the commands that change the conversation are on."""
        return not self.busy

    @property
    def running_tasks(self) -> tuple[Task, ...]:
        return tuple(t for t in self.tasks if t.state == RUNNING)

    @property
    def commands(self) -> tuple[Task, ...]:
        """The background commands still running."""
        return tuple(t for t in self.running_tasks if t.command)

    @property
    def status(self) -> str:
        if self.asks:
            return NEEDS_INPUT
        if self.busy:
            return WORKING
        if self.failed:
            return FAILED
        return REVIEW if self.unseen or any(not e.seen for e in self.edits) else IDLE

    @property
    def name(self) -> str:
        """Conversation name: the one given in /rename, otherwise the first prompt."""
        first = next((e.text for e in self.entries if e.role == "user"), "")
        return self.title or first.split("\n")[0] or "New conversation"

    def add(self: T, entry: Entry) -> T:
        return self.set(entries=self.entries + (entry,))

    def replace_last(self: T, entry: Entry) -> T:
        return self.set(entries=self.entries[:-1] + (entry,))


class Chat(Talk):
    """The app: the conversation on the screen (the fields of `Talk`), the others, and what they share."""

    others: tuple[Talk, ...] = ()
    api_key: str | None = field(default=None, repr=False)
    models: tuple[tuple[str, str], ...] = MODELS  # replaced by the list from the API when it arrives
    limits: Any = field(default_factory=dict)  # model -> (window, input price, output price), from the API
    prefs: Prefs = Prefs()
    ask_seq: int = 0
    run_seq: int = 0  # the last run given out; it only goes up, so a closed conversation never lends its run
    closed: frozenset = frozenset()  # collapsed side panel sections
    menu: int = 0  # item marked in the popup; -1 closes the file popup
    prompts: tuple[str, ...] = ()
    hist_pos: int = -1
    benches: tuple = ()  # Bench of each project whose files were opened
    bench_open: bool = False  # the files show beside the conversation
    debugging: bool = False  # the debug pane is showing
    focused: bool = False  # focus mode: only the conversation, without what surrounds it
    intro: bool = False  # the opening animation is playing (True at startup)

    @property
    def talks(self) -> tuple[Talk, ...]:
        """Every open conversation, in the order they were opened."""
        return tuple(sorted((self, *self.others), key=attrgetter("number")))

    @property
    def bench_at(self) -> int:
        """Where in `benches` the one of this conversation's project is; -1 without one."""
        return next((i for i, b in enumerate(self.benches) if b.root == self.root), -1)

    @property
    def bench(self) -> Any:
        i = self.bench_at
        return self.benches[i] if i >= 0 else None

    @property
    def bench_shown(self) -> bool:
        return self.bench_open and self.bench is not None and not self.playing_intro

    @property
    def tree_shown(self) -> bool:
        return self.bench_shown and not self.bench.on_editor

    @property
    def file_marked(self) -> bool:
        return self.tree_shown and self.bench.files.on_file

    @property
    def commands_running(self) -> bool:
        return any(t.commands for t in self.talks)

    @property
    def ready(self) -> bool:
        """Can we chat? An OpenRouter name needs a key; a ready Model does not."""
        return bool(self.api_key) or not isinstance(self.model, str)

    @property
    def playing_intro(self) -> bool:
        return self.prefs.intro and self.intro
