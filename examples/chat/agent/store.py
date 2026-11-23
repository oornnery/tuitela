"""Histórico do chat em disco: prompts (para ↑/↓) e conversas salvas (para /resume).

Fica em $XDG_STATE_HOME/tela-chat (padrão ~/.local/state/tela-chat). Tudo roda como cmd
(numa thread), então o update continua sem fazer IO.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic_ai.messages import ModelMessagesTypeAdapter

MAX_PROMPTS = 500
MAX_SESSIONS_LISTED = 50
TITLE_CHARS = 60


def state_dir() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "tela-chat"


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
            continue  # linha corrompida: ignora em vez de perder o resto
        if isinstance(value, str):
            out.append(value)
    return tuple(out)


def load_prefs() -> dict:
    """Preferências da tela salvas (só as chaves com valor True/False); vazio se não houver arquivo."""
    try:
        data = json.loads((state_dir() / "prefs.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, bool)} if isinstance(data, dict) else {}


def save_prefs(prefs: dict):
    """Cmd: grava as preferências. Erro de disco não derruba o chat."""

    def run() -> None:
        path = state_dir() / "prefs.json"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(prefs), encoding="utf-8")
        except OSError:
            return None
        return None

    return run


def save_prompt(prompt: str):
    """Cmd: acrescenta o prompt ao arquivo. Erro de disco não derruba o chat."""

    def run() -> None:
        path = state_dir() / "prompts.jsonl"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(prompt, ensure_ascii=False) + "\n")
        except OSError:
            return None
        return None

    return run


# ---------------------------------------------------------------- conversas


@dataclass(frozen=True)
class SessionLoaded:
    id: str
    model: str
    entries: tuple[dict, ...]
    history: tuple
    title: str = ""  # nome dado com /rename (vazio: a tela mostra a primeira pergunta)


@dataclass(frozen=True)
class SessionFailed:
    error: str


def save_session(session_id: str, model: str, entries: list[dict], history: tuple, title: str = ""):
    """Cmd: grava a conversa (entradas da tela + mensagens para o modelo)."""

    def run() -> None:
        path = state_dir() / "sessions" / f"{session_id}.json"
        data = {
            "id": session_id,
            "model": model,
            "title": title,
            "entries": entries,
            "history": json.loads(ModelMessagesTypeAdapter.dump_json(list(history))),
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)  # troca atômica: nunca fica um arquivo pela metade
        except OSError:
            return None
        return None

    return run


def list_sessions() -> list[tuple[str, str]]:
    """[(id, título)] das conversas salvas, da mais nova para a mais velha."""
    folder = state_dir() / "sessions"
    out = []
    for path in sorted(folder.glob("*.json"), reverse=True)[:MAX_SESSIONS_LISTED]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        first = next((e.get("text", "") for e in data.get("entries", []) if e.get("role") == "user"), "")
        title = data.get("title") if isinstance(data.get("title"), str) else ""
        out.append((path.stem, (title or first).replace("\n", " ")[:TITLE_CHARS] or "(empty)"))
    return out


def load_session(session_id: str):
    """Cmd: lê uma conversa salva e devolve SessionLoaded (ou SessionFailed)."""

    def run() -> Any:
        path = state_dir() / "sessions" / f"{Path(session_id).name}.json"  # .name: sem ../
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            history = tuple(ModelMessagesTypeAdapter.validate_python(data.get("history", [])))
            entries = tuple(e for e in data.get("entries", []) if isinstance(e, dict) and "role" in e)
        except (OSError, json.JSONDecodeError, ValueError) as e:
            return SessionFailed(f"{type(e).__name__}: {e}")
        title = data.get("title") if isinstance(data.get("title"), str) else ""
        return SessionLoaded(data.get("id", session_id), data.get("model", ""), entries, history, title)

    return run
