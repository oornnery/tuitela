"""assert_snapshot: a missing snapshot fails (a renamed or deleted file must not pass silently) unless
TUITELA_UPDATE_SNAPSHOTS asks to write it."""

import pytest

from tuitela import Text
from tuitela.testing import assert_snapshot


def test_a_missing_snapshot_fails_and_is_not_written(tmp_path, monkeypatch):
    monkeypatch.delenv("TUITELA_UPDATE_SNAPSHOTS", raising=False)
    path = tmp_path / "missing.txt"
    with pytest.raises(AssertionError, match="snapshot missing"):
        assert_snapshot(Text("hi"), 4, 1, path)
    assert not path.exists()


def test_the_variable_writes_the_snapshot_then_it_is_compared(tmp_path, monkeypatch):
    path = tmp_path / "new" / "hi.txt"
    monkeypatch.setenv("TUITELA_UPDATE_SNAPSHOTS", "1")
    assert_snapshot(Text("hi"), 4, 1, path)
    assert path.read_text() == "hi\n"
    monkeypatch.delenv("TUITELA_UPDATE_SNAPSHOTS")
    assert_snapshot(Text("hi"), 4, 1, path)
    with pytest.raises(AssertionError, match="snapshot differs"):
        assert_snapshot(Text("ho"), 4, 1, path)
