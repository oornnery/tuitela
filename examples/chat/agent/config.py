"""Agent configuration: model, working folder, instructions and harness options."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # the banner would go to stdout and garble the screen

MODEL = os.environ.get("TUITELA_CHAT_MODEL", "anthropic/claude-haiku-5.5")
MODELS = (
    ("anthropic/claude-haiku-5.5", "fast and cheap"),
    ("anthropic/claude-sonnet-5.6", "balanced"),
    ("anthropic/claude-opus-5.6", "most capable"),
    ("deepseek/deepseek-v4.1-flash", "very cheap"),
)
ROOT = Path.cwd().resolve()


def git_branch(root: Path) -> str:
    """Current branch, read from .git/HEAD (without running git); empty outside a repository."""
    try:
        head = (root / ".git" / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return head.removeprefix("ref: refs/heads/") if head.startswith("ref: ") else head[:8]


INSTRUCTIONS = (
    "You are a coding assistant in a terminal. Reply in the language the user writes in, short and direct, "
    "using simple markdown. Use the file and shell tools when they help, and web search for recent "
    "information. If you need the user to choose between options, use ask_user_question. Writes and "
    "commands may ask for permission; if the user says no, do not insist. Start servers and watchers with "
    "start_command, and stop the ones no longer needed. Hand self-contained work to a sub-agent, in the "
    "background when you can go on without it. For work of several steps, write a plan and keep it up to date. "
    "Save to memory only what later conversations about this project need, never a secret."
)

# model thinking (OpenRouter `reasoning.effort`)
EFFORTS = (("off", "no thinking"), ("low", "thinks a little"), ("medium", "thinks more"), ("high", "thinks a lot"))
# modes of the harness Permissions
MODES = (("read-only", "asks before writing files and running commands"),
         ("auto", "writes and runs; asks only for risky commands (rm -rf, git push, sudo…)"),
         ("full", "never asks"))
SEARCH_RESULTS = 5
