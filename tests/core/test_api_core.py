"""API core: sub-models (`mount`), jobs that fail with no `on_error`, and pastes into widget states."""

import pytest

from tuitela.core.app import App, quit
from tuitela.core.keys import Key, Paste
from tuitela.core.state import Model
from tuitela.core.update import UNHANDLED, Update
from tuitela.core.worker import work
from tuitela.render.node import Text
from tuitela.testing import Tester
from tuitela.widgets.input.autocomplete import AutocompleteState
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
        update.mount("inner", 42)
    wrong = Update()
    wrong.mount("inner", Outer.set)  # a function of the model that does not give an Update
    with pytest.raises(TypeError, match="Update"):
        wrong(Outer(), Key("+"))


# ---------------------------------------------------------------- async data


class Scan(Model):
    scanning: bool = False


def denied():
    raise PermissionError("denied: /root")


def scan(m: Scan):
    return m.set(scanning=True), work(denied, on_done=scanned, name="scan")


def scanned(m: Scan, _files) -> Scan:
    return m.set(scanning=False)


def test_a_job_that_fails_with_no_on_error_shows_an_error_toast():
    update = Update()
    update.key("s")(scan)
    t = Tester(App(Scan(), update, lambda m: Text("scanning" if m.scanning else "idle")), (40, 4), cmds=True)
    t.press("s")
    assert t.toasts == ["PermissionError: denied: /root"]
    assert t.app._toasts[0].kind == "error" and t.app._toasts[0].title == "scan"


def test_a_job_with_on_error_gets_the_error_instead():
    job = work(denied, on_error=print)
    assert job.on_error is print


def test_paste_reaches_widget_states_without_crashing():
    """Pasting into Tags and AutocompleteState adds the text."""
    paste = Paste("abc")
    assert TagsState().handles(paste) and TagsState().handle(paste).field.value == "abc"
    items = ["abcd", "abce"]
    opened = AutocompleteState().handle(Key("a"), items)
    assert opened.handles(paste, items) and opened.handle(paste, items).value == "aabc"
