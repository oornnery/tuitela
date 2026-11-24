"""A multiline Field: enter and tab obey max_length and allowed, as typed characters do."""

from tuitela import Field, Key


def pressed(field: Field, *keys: str) -> Field:
    for key in keys:
        field = field.handle(Key(key))
    return field


def test_enter_and_tab_stop_at_max_length():
    full = Field("abcde", multiline=True, max_length=5).set(cursor=5)
    assert pressed(full, "enter", "tab").value == "abcde"
    room = Field("ab", multiline=True, max_length=3).set(cursor=2)
    assert pressed(room, "tab").value == "ab"  # a tab is four spaces: it does not fit
    assert pressed(room, "enter", "enter").value == "ab\n"


def test_enter_and_tab_obey_allowed():
    digits = Field("12", multiline=True, allowed="[0-9]").set(cursor=2)
    assert pressed(digits, "enter", "tab").value == "12"
    lines = Field("12", multiline=True, allowed="[0-9\n]").set(cursor=2)
    assert pressed(lines, "enter", "3").value == "12\n3"


def test_enter_replaces_a_selection_within_the_limit():
    field = Field("abc", multiline=True, max_length=3).set(cursor=3, anchor=1)
    assert pressed(field, "enter").value == "a\n"
