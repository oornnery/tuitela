"""API core: the state protocol (`bind`), sub-models (`mount`), automatic focus and async data."""

import pytest

from tuitela.core.app import App, quit
from tuitela.core.focus import Focus
from tuitela.core.keys import Click, Key, Paste
from tuitela.core.protocols import Handles
from tuitela.core.resource import Loaded, Resource, load
from tuitela.core.state import Field, Model, Selection
from tuitela.core.update import UNHANDLED, Update
from tuitela.render.node import Text, render_to_string
from tuitela.testing import Tester, press
from tuitela.widgets.controls import TagsState
from tuitela.widgets.suggest import Suggest

# ---------------------------------------------------------------- state protocol


def test_state_widgets_satisfy_handles_protocol():
    for state in (Field(), Selection(count=3), TagsState()):
        assert isinstance(state, Handles)


class Form(Model):
    name: Field = Field()
    sel: Selection = Selection(count=3)
    city: Suggest = Suggest()
    typing: bool = True
    quits: int = 0


def test_bind_routes_keys_and_paste_to_state_field():
    update = Update()
    update.bind("name")
    m = press(update, Form(), "h", "i", Paste(" tuitela"))
    assert m.name.value == "hi tuitela"


def test_bind_passes_on_keys_the_state_does_not_handle():
    update = Update()
    update.bind("sel")

    @update.on(Key, name="x")
    def other(m: Form) -> Form:
        return m.set(quits=m.quits + 1)

    m = press(update, Form(), "down", "x")
    assert m.sel.index == 1 and m.quits == 1
    assert update.dispatch(Form(), Key("z")) is UNHANDLED


def test_bind_respects_when_and_extra_args():
    update = Update()
    update.bind("name", when=lambda m: m.typing)
    update.bind("city", args=lambda m: (("Recife", "Rio"),))
    assert press(update, Form(typing=False), "a").name.value == ""
    m = press(update, Form(typing=False), "R", "e")
    assert m.city.value == "Re" and m.city.matches(("Recife", "Rio")) == [("Recife", "")]


def test_bind_validates_name():
    with pytest.raises(ValueError, match="name"):
        Update().bind("")


# ---------------------------------------------------------------- sub-models


class Inner(Model):
    n: int = 0


class Outer(Model):
    inner: Inner = Inner()
    other: int = 0


def test_mount_delegates_and_keeps_cmd():
    sub = Update()

    @sub.key("+")
    def inc(s: Inner):
        return s.set(n=s.n + 1)

    @sub.key("c")
    def with_cmd(s: Inner):
        return s, quit

    update = Update()
    update.mount(lambda m: m.inner, lambda m, s: m.set(inner=s), sub)
    assert press(update, Outer(), "+", "+").inner.n == 2
    model, cmd = update(Outer(), Key("c"))
    assert isinstance(model, Outer) and cmd is quit
    assert update.dispatch(Outer(), Key("z")) is UNHANDLED


def test_mount_when_and_help_from_sub_update():
    sub = Update()
    sub.key("+", help="add")(lambda s: s.set(n=s.n + 1))
    update = Update()
    update.mount(lambda m: m.inner, lambda m, s: m.set(inner=s), sub, when=lambda m: m.other == 0)
    assert press(update, Outer(other=1), "+").inner.n == 0
    assert press(update, Outer(), "+").inner.n == 1


# ---------------------------------------------------------------- focus


def test_focus_model_moves_and_validates():
    f = Focus(("a", "b", "c"))
    assert f.current == "a" and f.is_on("a") and not f.is_on("b")
    assert f.next().current == "b" and f.prev().current == "c"
    assert f.to("c").next().current == "a"
    assert f.next() is not f and f.current == "a"
    with pytest.raises(ValueError, match="unknown"):
        f.to("z")
    with pytest.raises(ValueError, match="at least one"):
        Focus(())
    with pytest.raises(ValueError, match="repeated"):
        Focus(("a", "a"))
    assert Focus(("a", "b"), "b").current == "b"


class Screen(Model):
    focus: Focus = Focus(("list", "search", "save"))
    saved: bool = False


def screen_update() -> Update:
    update = Update()
    update.focus("focus", help="next")
    return update


def test_update_focus_handles_tab_and_shift_tab():
    update = screen_update()
    assert press(update, Screen(), "tab").focus.current == "search"
    assert press(update, Screen(), "shift+tab").focus.current == "save"
    assert ("tab", "next") in update.bindings()


def test_update_focus_custom_keys_and_click_on_name():
    update = Update()
    update.focus("focus", next=("down",), prev=("up",))
    assert press(update, Screen(), "down", "down", "up").focus.current == "search"
    assert press(update, Screen(), Click(0, 0, target="save")).focus.current == "save"
    assert update.dispatch(Screen(), Click(0, 0, target="other")) is UNHANDLED


def test_update_focus_click_only_when_no_earlier_handler_matched():
    update = Update()

    @update.on(Click, target="save")
    def save(m: Screen) -> Screen:
        return m.set(saved=True)

    update.focus("focus")
    m = press(update, Screen(), Click(0, 0, target="save"))
    assert m.saved and m.focus.current == "list"


def test_focus_in_a_running_app():
    def view(m: Screen):
        return Text(f"focus: {m.focus.current}")

    t = Tester(App(Screen(), screen_update(), view))
    t.press("tab", "tab")
    assert "focus: save" in t.screen()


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


def test_load_delivers_ready_or_failed():
    assert load(lambda: 42, "n")() == Loaded("n", Resource.ready(42))

    def boom():
        raise OSError("no network")

    assert load(boom, "n")() == Loaded("n", Resource.failed("no network"))
    with pytest.raises(ValueError, match="function"):
        load(42, "n")  # type: ignore[arg-type]


def test_load_flows_through_update():
    class Data(Model):
        users: Resource = Resource.loading()

    update = Update()

    @update.on(Loaded, tag="users")
    def loaded(m: Data, msg: Loaded) -> Data:
        return m.set(users=msg.resource)

    m = update(Data(), load(lambda: ("ana",), "users")())
    assert m.users.value == ("ana",)
    assert render_to_string(Text(str(m.users.value)), 10, 1) == "('ana',)"


def test_paste_reaches_bound_states_without_crashing():
    """Pasting into a field bound with bind: Field/Tags/Suggest get the text; Selection ignores it."""
    from tuitela import Paste, Selection, Suggest, TagsState

    paste = Paste("abc")
    assert Selection(count=3).handles(paste) is False and Selection(count=3).handle(paste) == Selection(count=3)
    assert TagsState().handles(paste) and TagsState().handle(paste).field.value == "abc"
    items = ["abcd", "abce"]
    opened = Suggest().handle(Key("a"), items)
    assert opened.handles(paste, items) and opened.handle(paste, items).value == "aabc"


def test_focus_when_lets_another_widget_use_tab():
    class Editor(Model):
        focus: Focus = Focus(("a", "b"))
        editing: bool = False

    update = Update()
    update.focus("focus", when=lambda m: not m.editing)
    assert update(Editor(), Key("tab")).focus.current == "b"
    assert update(Editor(editing=True), Key("tab")) == Editor(editing=True)
