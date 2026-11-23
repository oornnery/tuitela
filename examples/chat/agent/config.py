"""Configuração do agente: modelo, pasta de trabalho, instruções e opções do harness."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # o banner iria para o stdout e sujaria a tela

MODEL = os.environ.get("TELA_CHAT_MODEL", "anthropic/claude-haiku-5.5")
MODELS = (
    ("anthropic/claude-haiku-5.5", "fast and cheap"),
    ("anthropic/claude-sonnet-5.5", "balanced"),
    ("anthropic/claude-opus-5.5", "most capable"),
    ("deepseek/deepseek-v4.1-flash", "very cheap"),
)
ROOT = Path.cwd().resolve()


def git_branch(root: Path) -> str:
    """Branch atual lendo .git/HEAD (sem rodar o git); vazio fora de um repositório."""
    try:
        head = (root / ".git" / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return head.removeprefix("ref: refs/heads/") if head.startswith("ref: ") else head[:8]


BRANCH = git_branch(ROOT)

INSTRUCTIONS = (
    "You are a coding assistant in a terminal. Reply in the language the user writes in, short and direct, "
    "using simple markdown. Use the file and shell tools when they help, and web search for recent "
    "information. If you need the user to choose between options, use ask_user_question. Writes and "
    "commands may ask for permission; if the user says no, do not insist."
)

# pensamento do modelo (OpenRouter `reasoning.effort`)
EFFORTS = (("off", "no thinking"), ("low", "thinks a little"), ("medium", "thinks more"), ("high", "thinks a lot"))
# modos do Permissions do harness
MODES = (("read-only", "asks before writing files and running commands"),
         ("auto", "writes and runs; asks only for risky commands (rm -rf, git push, sudo…)"),
         ("full", "never asks"))
SEARCH_RESULTS = 5
