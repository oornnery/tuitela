"""Opening animation: the library's Logo, appearing pixel by pixel over rain, with a subtitle that decodes."""

from __future__ import annotations

from tuitela import Logo, Text, col

from .config import INTRO_SUBTITLE

WORD = "tuitela"


def intro_view(frame: int):
    hint = Text("press any key to skip", style="$muted", align="center")
    return col(Logo(WORD, frame, subtitle=INTRO_SUBTITLE, rain=True, grow=1), hint)
