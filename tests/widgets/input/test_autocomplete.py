"""Autocomplete with given suggestions."""

import pytest

from tuitela import (
    Autocomplete,
    Field,
    render,
    render_to_string,
)


def test_autocomplete_shows_given_suggestions_for_a_plain_field():
    field = Field("/he")
    rows = [("/help", "show help"), ("/hello", "")]
    buf = render(Autocomplete(field, suggestions=rows, index=1, query="/he", id="menu"), 40, 5)
    lines = buf.lines()
    assert lines[0].startswith("/he") and "/help" in lines[1] and "show help" in lines[1] and "/hello" in lines[2]
    assert {("menu", 0), ("menu", 1)} <= {t for t, _ in buf.regions}
    assert "/help" not in render_to_string(Autocomplete(field, suggestions=[]), 40, 5)
    with pytest.raises(ValueError, match="suggestions"):
        Autocomplete(field)
