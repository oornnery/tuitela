"""Opening animation: the library's Logo, appearing pixel by pixel over rain, with a subtitle that decodes."""

from __future__ import annotations

from tuitela import Logo, Text, col

from .config import INTRO_HOLD, INTRO_SUBTITLE
from .state import Chat

WORD = "tuitela"


def end_intro(m: Chat) -> Chat:
    """The logo was read (or a key skipped it): the chat opens."""
    return m.set(intro=False)


def intro_view():
    hint = Text("press any key to skip", style="$muted", align="center")
    return col(Logo(WORD, subtitle=INTRO_SUBTITLE, rain=True, hold=INTRO_HOLD, on_done=end_intro, grow=1), hint)
