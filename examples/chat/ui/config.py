"""Screen configuration: timings, sizes and symbols (change here for a different look)."""

from __future__ import annotations

from tuitela import Logo

TICK = 0.1
TERMINAL_KEY = "f3"  # opens and hides the terminal pane; it is never sent to the shell
TERMINAL_ROWS = 14  # height of the terminal pane, with its border
INTRO_TICK = 0.04
INTRO_SUBTITLE = "chat · your terminal assistant"
INTRO_HOLD = 50  # frames (2 s) the finished logo stays, so the subtitle can be read
INTRO_FRAMES = Logo.finish(INTRO_SUBTITLE) + INTRO_HOLD  # the whole opening animation
MENU_ROWS = 8
THINK_PREVIEW = 3  # lines of thinking shown while the model thinks

BULLET = "•"
RESULT = "└"
LOGO = "*"
RAW_ICON = "≡"  # next to the bullet: the content as received
COPY_ICON = "⧉"  # at the right of an answer: copy it
ICON_ROOM = "  "  # after the copy icon: some fonts draw it wider than one cell, and the scrollbar is next
PENCIL = "✎"  # next to the conversation name: click to rename
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
