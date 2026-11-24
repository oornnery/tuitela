from tuitela import KeyValueState
from tuitela.core.keys import Key, Paste


def test_a_paste_goes_into_the_current_cell():
    s = KeyValueState().handle(Key("tab")).handle(Paste("Accept"))
    assert "Accept" in (s.current.key.value, s.current.value.value)  # no crash, the text lands in the cell
