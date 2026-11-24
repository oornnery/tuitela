"""ClosableTabs."""

from tuitela import (
    render,
)
from tuitela.widgets.data.tabs import ClosableTabs


def test_closable_tabs_close_target_is_separate():
    buf = render(ClosableTabs(["one", "two"], 0, id="tabs"), 30, 2)
    line = buf.lines()[0]
    assert "one ×" in line and "two ×" in line
    close = line.index("×")
    assert buf.target_at(close, 0) == ("tabs", "close", 0)
    assert buf.target_at(1, 0) == ("tabs", 0)
