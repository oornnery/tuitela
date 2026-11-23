"""Configuração do agente: modelo, pasta de trabalho, instruções e opções do harness."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # o banner iria para o stdout e sujaria a tela

MODEL = os.environ.get("TELA_CHAT_MODEL", "anthropic/claude-haiku-5.5")
MODELS = (
    ("anthropic/claude-haiku-5.5", "rápido e barato"),
    ("anthropic/claude-sonnet-5.5", "equilibrado"),
    ("anthropic/claude-opus-5.5", "o mais capaz"),
    ("deepseek/deepseek-v4.1-flash", "muito barato"),
)
ROOT = Path.cwd().resolve()

INSTRUCTIONS = (
    "Você é um assistente de programação num terminal. Responda em português, de forma curta e direta, "
    "usando markdown simples. Use as ferramentas de arquivo e de shell quando ajudar, e a busca na web para "
    "informação recente. Se precisar que o usuário escolha entre opções, use ask_user_question. Escritas e "
    "comandos podem pedir permissão; se o usuário negar, não insista."
)

# pensamento do modelo (OpenRouter `reasoning.effort`)
EFFORTS = (("off", "sem pensamento"), ("low", "pensa pouco"), ("medium", "pensa mais"), ("high", "pensa muito"))
# modos do Permissions do harness
MODES = (("read-only", "pergunta antes de escrever arquivos e rodar comandos"),
         ("auto", "escreve e roda; pergunta só comandos arriscados (rm -rf, git push, sudo…)"),
         ("full", "não pergunta nada"))
SEARCH_RESULTS = 5
