"""Chat no estilo Claude Code: tela + Pydantic AI + Pydantic AI Harness + OpenRouter.

    uv run --group chat python examples/chat

Precisa de OPENROUTER_API_KEY no ambiente. Modelo: TELA_CHAT_MODEL (padrão em agent/config.py).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

if __package__ in (None, ""):  # rodando como `python examples/chat`: torna `chat` importável
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "chat"

from tela import App  # noqa: E402

from .agent.models import fetch_models  # noqa: E402
from .agent.store import load_prompts, new_session_id  # noqa: E402
from .ui.state import Chat  # noqa: E402
from .ui.update import subscriptions, update  # noqa: E402
from .ui.view import view  # noqa: E402


def main() -> None:
    model = Chat(api_key=os.environ.get("OPENROUTER_API_KEY"), prompts=load_prompts(), session=new_session_id())
    App(model, update, view, init=fetch_models, subscriptions=subscriptions, quit_on_ctrl_c=False, hover=True,
        theme_key="ctrl+t", border="square").run()


if __name__ == "__main__":
    main()
