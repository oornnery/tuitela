"""What the agent knows about a project before you say anything: the instructions its repository keeps for agents, and
the notes the agent wrote about it in other conversations.

The notes are Markdown files in the chat's own folder ($XDG_STATE_HOME/tuitela-chat/memory), one folder per project:
nothing is added to the repository, and no project sees the notes of another.
"""

from __future__ import annotations

import hashlib
from functools import cache
from pathlib import Path
from typing import Any

from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness import Memory
from pydantic_ai_harness.memory import FileMemoryStore

from .config import git_branch
from .store import state_dir

INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")  # the harness RepoContext loads the first one that exists
MEMORY_WRITES = ("write_memory", "delete_memory")
NOTEBOOK = "main"  # the folder the harness keeps the notes of an agent in
HASH_CHARS = 12  # of the path: two folders with one name keep apart


def memory_dir(root: Path) -> Path:
    key = hashlib.sha256(str(root).encode()).hexdigest()[:HASH_CHARS]
    return state_dir() / "memory" / f"{root.name or 'root'}-{key}"


@cache
def _store(folder: Path) -> FileMemoryStore:
    """One per folder: two conversations of a project take turns to write."""
    return FileMemoryStore(".", workspace=LocalWorkspaceBackend(folder))


def memory(root: Path) -> Memory:
    folder = memory_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    return Memory(_store(folder), agent_name=NOTEBOOK)


def instructions_of(root: Path) -> str:
    """The name of the file the agent reads its instructions from; empty without one. A link to any other file is
    skipped, as the harness does."""
    for name in INSTRUCTION_FILES:
        real = (root / name).resolve()
        if real.is_file() and real.name in INSTRUCTION_FILES and real.parent == root.resolve():
            return real.name
    return ""


def notes_of(root: Path) -> tuple[str, ...]:
    folder = memory_dir(root) / NOTEBOOK
    return tuple(sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.md")))


def look(root: Path) -> dict[str, Any]:
    """The fields of a conversation that come from its folder. Reads a few names: fast enough for the update."""
    return {"branch": git_branch(root), "instructions": instructions_of(root), "notes": notes_of(root)}


def note_path(root: Path, name: str) -> Path:
    return memory_dir(root) / NOTEBOOK / name


def read_note(root: Path, name: str) -> str:
    try:
        return note_path(root, name).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return f"{type(e).__name__}: {e}"


def forget_note(root: Path, name: str) -> None:
    note_path(root, name).unlink(missing_ok=True)
