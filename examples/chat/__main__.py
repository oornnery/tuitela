"""Chat in the style of Claude Code: tuitela + Pydantic AI + Pydantic AI Harness + OpenRouter.

    uv run --group chat examples/chat

Needs OPENROUTER_API_KEY in the environment. Model: TUITELA_CHAT_MODEL (default in agent/config.py).
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # makes `chat` importable from any folder

from chat.agent.config import ROOT
from chat.agent.models import fetch_models
from chat.agent.project import look
from chat.agent.store import load_prefs, load_prompts, new_session_id
from chat.ui import closing
from chat.ui.commands import exit_question
from chat.ui.state import Chat, Prefs
from chat.ui.update import update
from chat.ui.view import view
from tuitela import App, AppKeys


def main() -> None:
    logging.getLogger().addHandler(logging.NullHandler())  # else Python prints over the screen; f8 has the errors
    known = Prefs.__dataclass_fields__
    prefs = Prefs(**{k: v for k, v in load_prefs().items() if k in known})
    model = Chat(api_key=os.environ.get("OPENROUTER_API_KEY"), prompts=load_prompts(), session=new_session_id(),
                 prefs=prefs, intro=True, **look(ROOT))
    app = App(model, update, view, init=fetch_models, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=exit_question,
              hover=True, select=True, border="square")
    closing.run(app)


if __name__ == "__main__":
    main()
