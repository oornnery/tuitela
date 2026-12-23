"""Chat history on disk: prompts (for ↑/↓) and saved conversations (for /resume).

Lives in $XDG_STATE_HOME/tuitela-chat (default ~/.local/state/tuitela-chat). Everything runs as a cmd
(in a thread), so the update never does IO.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_ai.messages import ModelMessagesTypeAdapter
from pydantic_ai_harness.planning import PlanItem

MAX_PROMPTS = 500
MAX_SESSIONS_LISTED = 50
TITLE_CHARS = 60
CHARS_PER_TOKEN = 4  # rough size of a token, to estimate the context of old sessions


def state_dir() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "tuitela-chat"


def new_session_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


# ---------------------------------------------------------------- prompts


def load_prompts() -> tuple[str, ...]:
    path = state_dir() / "prompts.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ()
    out = []
    for line in lines[-MAX_PROMPTS:]:
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue  # corrupted line: skip it instead of losing the rest
        if isinstance(value, str):
            out.append(value)
    return tuple(out)


def load_prefs() -> dict:
    """Saved screen preferences (only keys with True/False values); empty when there is no file."""
    try:
        data = json.loads((state_dir() / "prefs.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, bool)} if isinstance(data, dict) else {}


def save_prefs(prefs: dict):
    """Cmd: write the preferences. A disk error does not bring the chat down."""

    def run() -> None:
        path = state_dir() / "prefs.json"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(prefs), encoding="utf-8")
        except OSError:
            return
        return

    return run


def save_prompt(prompt: str):
    """Cmd: append the prompt to the file. A disk error does not bring the chat down."""

    def run() -> None:
        path = state_dir() / "prompts.jsonl"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(prompt, ensure_ascii=False) + "\n")
        except OSError:
            return
        return

    return run


# ---------------------------------------------------------------- conversations


@dataclass(frozen=True)
class SessionLoaded:
    id: str
    model: str
    entries: tuple[dict, ...]
    history: tuple
    title: str = ""  # name given with /rename (empty: the screen shows the first prompt)
    # {"tokens": [in, out], "context": n, "cost": dollars}; context is estimated for sessions saved without it
    usage: dict = field(default_factory=dict)
    root: str = ""  # the project folder (empty in sessions saved without it)
    plan: tuple[PlanItem, ...] = ()


@dataclass(frozen=True)
class SessionFailed:
    error: str


def save_session(session_id: str, model: str, entries: list[dict], history: tuple, title: str = "",
                 usage: dict | None = None, root: str = "", plan: tuple[PlanItem, ...] = ()):
    """Cmd: write the conversation (screen entries + messages for the model)."""

    def run() -> None:
        path = state_dir() / "sessions" / f"{session_id}.json"
        data = {
            "id": session_id,
            "model": model,
            "title": title,
            "root": root,
            "usage": usage or {},
            "plan": [step.model_dump(mode="json") for step in plan],
            "entries": entries,
            "history": json.loads(ModelMessagesTypeAdapter.dump_json(list(history))),
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)  # atomic swap: never leaves a half-written file
        except OSError:
            return
        return

    return run


def session_saved(session_id: str) -> bool:
    return (state_dir() / "sessions" / f"{session_id}.json").exists()


def _saved() -> list[tuple[str, dict]]:
    """[(id, content)] of the saved conversations, newest first; one that cannot be read is left out."""
    folder = state_dir() / "sessions"
    out = []
    for path in sorted(folder.glob("*.json"), reverse=True)[:MAX_SESSIONS_LISTED]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            out.append((path.stem, data))
    return out


def list_sessions() -> list[tuple[str, str]]:
    """[(id, title)] of the saved conversations, newest first."""
    out = []
    for name, data in _saved():
        first = next((e.get("text", "") for e in data.get("entries", []) if e.get("role") == "user"), "")
        title = data.get("title") if isinstance(data.get("title"), str) else ""
        out.append((name, (title or first).replace("\n", " ")[:TITLE_CHARS] or "(empty)"))
    return out


def saved_projects() -> tuple[Path, ...]:
    """The folders of the saved conversations that still exist, the latest first."""
    roots = dict.fromkeys(str(data.get("root") or "") for _, data in _saved())
    return tuple(Path(root) for root in roots if root and Path(root).is_dir())


def load_session(session_id: str):
    """Cmd: read a saved conversation and return SessionLoaded (or SessionFailed)."""

    def run() -> Any:
        path = state_dir() / "sessions" / f"{Path(session_id).name}.json"  # .name: no ../
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            history = tuple(ModelMessagesTypeAdapter.validate_python(data.get("history", [])))
            entries = tuple(e for e in data.get("entries", []) if isinstance(e, dict) and "role" in e)
            plan = tuple(PlanItem.model_validate(step) for step in data.get("plan", []))
        except (OSError, json.JSONDecodeError, ValueError) as e:
            return SessionFailed(f"{type(e).__name__}: {e}")
        title = data.get("title") if isinstance(data.get("title"), str) else ""
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        if not usage.get("context"):  # saved before usage was stored: estimate from the size of the history
            usage = {**usage, "context": len(json.dumps(data.get("history", []))) // CHARS_PER_TOKEN}
        return SessionLoaded(data.get("id", session_id), data.get("model", ""), entries, history, title, usage,
                             str(data.get("root") or ""), plan)

    return run
