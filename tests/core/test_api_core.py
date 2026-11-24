"""API core: sub-models (`mount`), async data (`Resource`, `load`) and pastes into widget states."""

import pytest

from tuitela.core.app import quit
from tuitela.core.effects import Call
from tuitela.core.keys import Key, Paste
from tuitela.core.resource import Resource, load
from tuitela.core.state import Model
from tuitela.core.update import UNHANDLED, Update
from tuitela.widgets.input.autocomplete import Suggest
from tuitela.widgets.input.tags import TagsState

# ---------------------------------------------------------------- sub-models


class Inner(Model):
    n: int = 0


class Outer(Model):
    inner: Inner = Inner()
    other: int = 0


def inc(s: Inner) -> Inner:
    return s.set(n=s.n + 1)


def with_cmd(s: Inner):
    return s, quit


def test_mount_delegates_and_keeps_cmd():
    sub = Update()
    sub.key("+")(inc)
    sub.key("c")(with_cmd)
    update = Update()
    update.mount("inner", sub)
    assert update(update(Outer(), Key("+")), Key("+")).inner.n == 2
    model, cmd = update(Outer(), Key("c"))
    assert isinstance(model, Outer) and cmd is quit
    assert update.dispatch(Outer(), Key("z")) is UNHANDLED


def test_mount_when_and_validation():
    sub = Update()
    sub.key("+", help="add")(inc)
    update = Update()
    update.mount("inner", sub, unless="other")
    assert update(Outer(other=1), Key("+")).inner.n == 0
    assert update(Outer(), Key("+")).inner.n == 1
    with pytest.raises(ValueError, match="name"):
        update.mount("", sub)
    with pytest.raises(ValueError, match="Update"):
        update.mount("inner", inc)  # type: ignore[arg-type]


# ---------------------------------------------------------------- async data


def test_resource_states():
    loading = Resource.loading()
    assert loading.is_loading and loading.value is None and loading.error is None
    ready = Resource.ready([1, 2])
    assert not ready.is_loading and ready.value == [1, 2] and ready.error is None
    failed = Resource.failed("down")
    assert not failed.is_loading and failed.value is None and failed.error == "down"
    with pytest.raises(ValueError, match="status"):
        Resource(status="maybe")


def arrived(m, users: Resource):
    return users


def test_load_calls_on_done_with_ready_or_failed():
    assert load(lambda: 42, on_done=arrived)() == Call(arrived, Resource.ready(42))

    def boom():
        raise OSError("no network")

    assert load(boom, on_done=arrived)() == Call(arrived, Resource.failed("no network"))
    with pytest.raises(ValueError, match="function"):
        load(42, on_done=arrived)  # type: ignore[arg-type]


def test_paste_reaches_widget_states_without_crashing():
    """Pasting into Tags and Suggest adds the text."""
    paste = Paste("abc")
    assert TagsState().handles(paste) and TagsState().handle(paste).field.value == "abc"
    items = ["abcd", "abce"]
    opened = Suggest().handle(Key("a"), items)
    assert opened.handles(paste, items) and opened.handle(paste, items).value == "aabc"
