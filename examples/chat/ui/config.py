"""Screen configuration: timings, sizes and symbols (change here for a different look)."""

from __future__ import annotations

TERMINAL_KEY = "f3"  # opens and hides the terminal pane; it is never sent to the shell
FILES_KEY = "f6"  # shows and hides the files of the project
FOCUS_KEY = "f7"  # focus mode: only the conversation
DEBUG_KEY = "f8"  # shows and hides the steps of the agents
TERMINAL_ROWS = 14  # height of the terminal pane, with its border
INTRO_SUBTITLE = "chat · your terminal assistant"
INTRO_HOLD = 2.0  # seconds the finished logo stays, so the subtitle can be read
MENU_ROWS = 8
THINK_PREVIEW = 3  # lines of thinking shown while the model thinks

NO_KEY = "no OpenRouter key: set OPENROUTER_API_KEY in your shell and open the chat again"

BULLET = "•"
RESULT = "└"
LOGO = "*"
RAW_ICON = "≡"  # next to the bullet: the content as received
COPY_ICON = "⧉"  # at the right of an answer: copy it
ICON_ROOM = "  "  # after the copy icon: some fonts draw it wider than one cell, and the scrollbar is next
PENCIL = "✎"  # next to the conversation name: click to rename
