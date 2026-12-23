"""The App's view state: focus, key/click routing to the widgets, callbacks and screens.

Routing order of a key: the screen on top (a dialog is a modal screen), then the focused widget (if its state
handles the key; tab only when the state `keeps` it), then tab / shift+tab move the focus, then the app's update.
A click focuses the widget under the pointer and goes to it; an open dropdown (a focused state with `open`
true) gets every click until it closes. Paste goes to the focused widget, the wheel to the widget under it.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from contextlib import suppress
from dataclasses import dataclass, replace
from functools import partial
from typing import Any

from ..layout.overlay import BACKDROP
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import UNSET, Node, RenderContext, Widget, as_node
from ..widgets.dialogs.ask import confirm
from .effects import BACK, Pop, Push, split_result
from .keymap import key_from_label, key_label
from .keys import TAB_KEYS, Click, Key, MouseMove, Paste, Release, Scroll
from .update import UNHANDLED, Update
from .wiring import call, get_path, index, set_path

Entry = tuple[Hashable, Widget, Rect, Any]  # (key, node, rect, path) as registered on the Buffer
NOBODY = object()  # the focus of the screens below the top one: no widget there has it
INPUT = (Key, Paste, Click, Release, Scroll, MouseMove)  # what a dialog keeps from the screens below it


@dataclass(frozen=True)
class Screen:
    """A screen below the top one, kept while a pushed screen is open."""

    model: Any
    update: Callable
    view: Callable
    focus: Hashable | None
    focus_index: int
    focus_started: bool
    focus_before: Hashable | None  # where `focus_back()` goes on this screen
    views: dict
    on_close: Callable | None  # of the screen pushed above this one
    token: object  # names this screen in the callbacks it started (`Call.screen`)
    modal: bool  # a dialog
    opener: object  # token of the screen that pushed the one above: its `on_close` runs there


class Behind(Node):
    """A screen below the top one: drawn, but its widgets take no part in focus or routing."""

    __slots__ = ("child",)

    def __init__(self, child: Node) -> None:
        super().__init__()
        self.child = child

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        ctx, count = buf.ctx, len(buf.widgets)
        buf.ctx = RenderContext({}, NOBODY)
        try:
            self.child.render(buf, rect)
        finally:
            buf.ctx = ctx
            del buf.widgets[count:]




class Quit(Exception):
    """`raise Quit(model)` ends the app at once with that model as the final one (e.g. the choice the user just
    made); `raise Quit` (or `quit`) asks first when the App has `confirm_quit`."""


def quit(*_: Any) -> Any:
    """Ends the app, asking first when the App has `confirm_quit`: as an action (`on_yes=quit`,
    `update.key("x")(quit)`), as a cmd that keeps the model (`return m, quit`), or `quit()` in a handler."""
    raise Quit


@dataclass(frozen=True, slots=True)
class AppKeys:
    """The App's own keys: `quit` (taken only when neither the focused widget nor an active shortcut takes them;
    `()`: none), `theme` opens the theme picker, `screenshot` saves an SVG of the screen and `record` starts and
    stops an asciicast. `help` shows and hides a panel with every active shortcut and the focused widget's keys;
    `palette` opens them in a fuzzy finder, where picking one runs it as if pressed. Both are taken only when
    nothing in the app takes the key (a widget, a shortcut, a handler of the `Update`), and never from an update
    written as a plain function. None turns one off.

        App(model, update, view, keys=AppKeys(quit=("ctrl+q",), screenshot="f12", palette=None))
    """

    quit: tuple[str, ...] = ("q", "ctrl+c")
    theme: str | None = "ctrl+t"
    screenshot: str | None = None
    record: str | None = None
    help: str | None = "?"
    palette: str | None = "ctrl+p"

    def commands(self) -> tuple[str, ...]:
        """The keys the App takes only when the app's update leaves them alone: help and palette."""
        return tuple(k for k in (self.help, self.palette) if k)


def _quit_confirmed(model: Any) -> Any:
    raise Quit(model)


def _dismisses(msg: Any) -> bool:
    """esc, or a click outside a `Modal`: what closes a dialog when nothing in it takes it."""
    return getattr(msg, "name", None) == "esc" or (isinstance(msg, Click) and msg.target == BACKDROP)


_THE_APP = object()  # what `_key_taker` answers for a key that the focused widget leaves to the app


def _add_hint(pairs: list[tuple[str, str]], key: str, what: str) -> None:
    """Add the hint of one of the App's own keys, unless the app already shows that key."""
    label = key_label((key,))
    if all(k != label for k, _ in pairs):
        pairs.append((label, what))

def _typed(node: Widget | None, pairs: list[tuple[str, str]]) -> frozenset[tuple[str, str]]:
    """The shortcuts among `pairs` whose key the focused widget takes before the app (a text field types it)."""
    if node is None:
        return frozenset()
    return frozenset(pair for pair in pairs if node.handles(Key(key_from_label(pair[0]))))


class Router:
    """Mixin of `App`: everything about widgets, focus and screens. The App provides `model`, `update`, `view`,
    `_last` (the last frame), `_run(fn, *args)` (call, take the result, False on Quit) and `keys`."""

    model: Any
    update: Callable
    view: Callable
    keys: AppKeys
    confirm_quit: Callable[[Any], str | Push | None] | None
    _last: Buffer | None
    _drawn: Any

    def _spawn(self, cmd: Any) -> None:
        raise NotImplementedError

    def _effect(self, eff: Any) -> None:
        raise NotImplementedError

    def _init_router(self) -> None:
        self._focus: Hashable | None = None
        self._focus_index = 0  # draw position of the focused widget: where focus goes if it disappears
        self._focus_started = False  # the first frame gives the focus to the first widget; focus(None) stays so
        self._focus_before: Hashable | None = None  # the focus before the last focus(...): where focus_back() goes
        self._focus_inside = False  # the focus asked by focus(path) is not checked against a frame yet
        self._views: dict = {}  # states of widgets whose state is not in the model (key -> state)
        self._screens: list[Screen] = []
        self._indexed: tuple[Any, dict] = (object(), {})
        self._pointer: tuple[int, int] | None = None  # where the mouse was last seen (hover: Tooltip)
        self._token = object()  # names the screen on top in the callbacks it starts
        self._origin: object | None = None  # a screen below runs a callback: the effects it starts are its own
        self._own: tuple[Any, Hashable] | None = None  # (model, focus key) after the focused widget's write-back
        self._modal = False  # the screen on top is a dialog

    # ------------------------------------------------------------ update and callbacks

    def _shortcut(self, model: Any, key: Key) -> bool:
        update = self.update
        return isinstance(update, Update) and update.has_shortcut(model, key)

    def _update(self, model: Any, msg: Any) -> Any:
        """The app's update. A quit key that no widget took quits, unless a shortcut of the app takes it; in a
        dialog, the quit keys wait."""
        if self._modal:
            return self._dialog_update(model, msg)
        if isinstance(msg, Key) and msg.name in self.keys.quit and not self._shortcut(model, msg):
            raise Quit
        return self.update(model, msg)

    def _dialog_update(self, model: Any, msg: Any) -> Any:
        """A dialog's update. esc or a click outside closes it; what it does not handle that is not input (a job's
        result, a resize) goes to the screen under the dialogs."""
        if not isinstance(self.update, Update):
            return self.update(model, msg)
        result = self.update.dispatch(model, msg)
        if result is not UNHANDLED:
            return result
        if _dismisses(msg):
            return model, Pop()
        if not isinstance(msg, INPUT):
            self._pass_down(msg)
        return model

    def _pass_down(self, msg: Any) -> None:
        """A message a dialog does not handle that is not input (a job's result, a resize) goes to the screen
        under the dialogs, as it would with no dialog open."""
        for i in range(len(self._screens) - 1, -1, -1):
            if not self._screens[i].modal:
                if not self._run_below(i, self._screens[i].update, msg):
                    raise Quit
                return

    def _press(self, key: Key) -> bool:
        """A shortcut clicked on screen (the footer): an app shortcut goes to update even while a text field has
        the focus; the focused widget's own keys (its hints) go to the widget."""
        if key.name in self.keys.quit or key.name in self.keys.commands() or self._shortcut(self.model, key):
            return self._run(self._update, self.model, key)
        routed = self._route(key)
        return routed if routed is not None else self._run(self._update, self.model, key)

    def _ask_quit(self) -> bool:
        """Quit now (False: the app stops) or, when `confirm_quit` has a question for the model, ask first (True:
        the app goes on). The question is a text (Quit / Cancel) or a dialog of its own (`fx.choose`), which
        quits with `raise Quit(model)`."""
        question = None if self.confirm_quit is None else self.confirm_quit(self.base_model())
        if question is None:
            return False
        if isinstance(question, str):
            question = confirm(question, title="Quit", yes="Quit", danger=True, on_yes=_quit_confirmed,
                               also=self.keys.quit)
        self._effect(question)
        return True

    def _run(self, fn: Callable, *args: Any) -> bool:
        """Call update or a callback and take its result: the model, or (model, cmd). False when it quits;
        `raise Quit` (or `quit`) asks first with `confirm_quit`, `raise Quit(model)` quits at once."""
        try:
            self.model, cmd = split_result(fn(*args))
            self._spawn(cmd)  # a `quit` in the cmd raises Quit here, after the model was kept
        except Quit as q:
            if not q.args:
                return self._ask_quit()
            self.model = q.args[0]
            return False
        return True

    def _run_callback(self, fn: Callable, value: Any = UNSET) -> bool:
        return self._run(call, fn, self.model, value)

    def _owner(self) -> object:
        """The token of the screen the effects started now belong to."""
        return self._token if self._origin is None else self._origin

    def _deliver(self, screen: object | None, fn: Callable, value: Any = UNSET) -> bool:
        """Run a callback on the screen that started it: the top one, one below (its model changes where it
        waits), or none when that screen was closed (the callback is dropped)."""
        if screen is None or screen is self._token:
            return self._run_callback(fn, value)
        for i, below in enumerate(self._screens):
            if below.token is screen:
                return self._run_below(i, fn, value)
        return True

    def _run_below(self, i: int, fn: Callable, value: Any) -> bool:
        below = self._screens[i]
        origin, self._origin = self._origin, below.token
        try:
            model, cmd = split_result(call(fn, below.model, value))
            self._screens[i] = replace(below, model=model)
            self._spawn(cmd)
        except Quit as q:
            if not q.args:
                return self._ask_quit()
            self._screens[i] = replace(self._screens[i], model=q.args[0])
            return False
        finally:
            self._origin = origin
        return True

    def _model_of(self, screen: object) -> Any:
        """The model of the screen with this token (None: that screen was closed)."""
        if screen is self._token:
            return self.model
        return next((s.model for s in self._screens if s.token is screen), None)

    def _stack(self) -> list[tuple[object, Callable, Any]]:
        """(token, update, model) of every screen, the base one first."""
        return [*((s.token, s.update, s.model) for s in self._screens), (self._token, self.update, self.model)]

    # ------------------------------------------------------------ render context

    def _paths(self) -> dict:
        """id(state) -> path for the current model (walked again only when the model changes)."""
        if self._indexed[0] is not self.model:
            self._indexed = (self.model, index(self.model))
        return self._indexed[1]

    def _context(self, now: float) -> RenderContext:
        ctx = RenderContext(self._paths(), self._focus, views=self._views, now=now, pointer=self._pointer)
        ctx.hints = partial(self._hints, ctx)
        return ctx

    def _behind(self) -> list[Node]:
        return [Behind(as_node(s.view(s.model))) for s in self._screens]

    def _settle_focus(self, buf: Buffer) -> bool:
        """After a frame: the first frame focuses the first widget; a focused widget that disappeared passes the
        focus to the one now at its place. True when the focus changed (the frame must be drawn again)."""
        keys = [entry[0] for entry in buf.widgets if entry[1].focusable]
        if self._focus in keys:
            self._focus_index, self._focus_inside = keys.index(self._focus), False
            return False
        if self._focus_inside:  # focus("page") on a sub-model: its first widget, else none
            self._focus_inside = False
            focus = self._focus
            size = len(focus) if isinstance(focus, tuple) else 0
            inside = [k for k in keys if size and isinstance(k, tuple) and k[:size] == focus]
            self._focus = inside[0] if inside else None
            return True
        if self._focus_started and self._focus is None:
            return False
        new = keys[min(self._focus_index, len(keys) - 1)] if keys else None
        changed = new != self._focus
        self._focus, self._focus_started = new, self._focus_started or new is not None
        return changed

    # ------------------------------------------------------------ routing

    def _entries(self) -> list[Entry]:
        return self._last.widgets if self._last is not None else []

    def _focused(self) -> Entry | None:
        for entry in self._entries():
            if entry[0] == self._focus:
                return entry
        return None

    def _under(self, x: int, y: int, *, focusable: bool = True) -> list[Entry]:
        """The widgets under (x, y), the one on top first (a widget inside a Viewport before the Viewport)."""
        return [entry for entry in reversed(self._entries())
                if entry[2].contains(x, y) and (entry[1].focusable or not focusable)]

    def _around(self, entry: Entry) -> list[Entry]:
        """The scrolling areas (not focusable widgets) around the focused widget, the innermost first. Not found by
        position: the widget may be scrolled out of view."""
        entries = self._entries()
        at = next(i for i, e in enumerate(entries) if e is entry)
        return [e for i, e in reversed(list(enumerate(entries[:at])))
                if not e[1].focusable and i + e[1].inside >= at]

    def _fresh(self, entry: Entry) -> Widget:
        """The widget of `entry` with its current state (the model may have changed since the frame)."""
        key, node, _, path = entry
        if path is not None:
            with suppress(AttributeError, IndexError, TypeError):  # the model changed shape: keep the frame's state
                node.state = get_path(self.model, path)
        elif key in self._views:
            node.adopt(self._views[key])
        return node

    def _route(self, msg: Any) -> bool | None:
        """Give `msg` to the widgets. None: no widget took it (it goes to update); else whether the app runs on."""
        if isinstance(msg, MouseMove):
            self._pointer = (msg.x, msg.y)
        if isinstance(msg, (Key, Paste)):
            return self._route_key(msg)
        if isinstance(msg, Click):
            return self._route_click(msg)
        if isinstance(msg, (MouseMove, Release)):  # a drag started on a widget (a divider, a row) follows the pointer
            entry = self._focused()
            if entry is not None and self._fresh(entry).handles(msg):
                return self._react(entry, msg)
        if isinstance(msg, (Scroll, MouseMove, Release)):  # the innermost widget under the pointer that takes it
            for entry in self._under(msg.x, msg.y, focusable=False):
                if self._fresh(entry).handles(msg):
                    return self._react(entry, msg)
        return None

    def _route_key(self, msg: Any) -> bool | None:
        entry = self._focused()
        name = getattr(msg, "name", None)
        if entry is not None and self._kept(msg):
            return None
        taker = self._key_taker(entry, msg, name in TAB_KEYS) if entry is not None else None
        if taker is _THE_APP:
            return None
        if taker is not None:
            return self._react(taker, msg)
        if name in TAB_KEYS and any(e[1].focusable for e in self._entries()):
            self._move_focus(TAB_KEYS[name])
            return True
        return None

    def _kept(self, msg: Any) -> bool:
        """The key has a shortcut the app keeps (`update.key(..., keep=True)`): the focused widget does not get it."""
        keeps = getattr(self.update, "keeps", None)
        return isinstance(msg, Key) and callable(keeps) and keeps(self.model, msg)

    def _key_taker(self, entry: Any, msg: Any, tab: bool) -> Any:
        """The entry that takes a key: the focused widget or, for a key that is not tab, one around it that
        handles it (pgup/pgdn scroll the Viewport). A multiline text field (TextArea) takes tab to indent, and
        shift+tab, which it does not use, moves the focus: the way out of it. `_THE_APP`: a widget given
        `keeps=("tab",)` that does not use it leaves tab to the app's update. None: nobody takes it."""
        node = self._fresh(entry)
        widget_keeps = "tab" in getattr(node, "keeps", ())
        kept = widget_keeps or getattr(node, "multiline", False) or "tab" in getattr(node.state, "keeps", ())
        if (not tab or kept) and node.handles(msg):
            return entry
        if tab:
            return _THE_APP if widget_keeps else None
        return next((around for around in self._around(entry) if self._fresh(around).handles(msg)), None)

    def _route_click(self, msg: Click) -> bool | None:
        entry = self._focused()
        if entry is not None:
            node = self._fresh(entry)
            if getattr(node.state, "open", False) is True and node.handles(msg):  # an open dropdown
                return self._react(entry, msg)
        for entry in self._under(msg.x, msg.y, focusable=False):
            focusable = entry[1].focusable
            if focusable:  # the others (a Clickable, a scrolling area) take clicks on their own parts, not the focus
                self._focus, self._focus_started = entry[0], True
            if self._fresh(entry).handles(msg):
                return self._react(entry, msg)
            if focusable:
                return None
        return None

    def _own_since_frame(self) -> bool:
        """True when the model changed since the last frame only by the focused widget's own write-backs."""
        own = self._own
        return own is not None and own[0] is self.model and own[1] == self._focus

    def _own_turn(self, msg: Any) -> bool:
        """True when `msg` can route on the last frame although the model changed: the only change is the focused
        widget's own write-back, and `msg` is a key or paste that widget takes (`_fresh` reloads its state). A
        burst of keys typed into one field then builds one frame, not one per key.
        shortcut: arguments the view derives from that widget's state (suggestions computed from a draft) are one
        key stale within a burst; give such a widget a callback that sets them, which rebuilds the frame."""
        if not isinstance(msg, (Key, Paste)) or getattr(msg, "name", None) in TAB_KEYS or not self._own_since_frame():
            return False
        entry = self._focused()
        return entry is not None and self._fresh(entry).handles(msg)

    def _move_focus(self, step: int) -> None:
        keys = [entry[0] for entry in self._entries() if entry[1].focusable]
        at = keys.index(self._focus) if self._focus in keys else (-1 if step > 0 else 0)
        self._focus, self._focus_started = keys[(at + step) % len(keys)], True

    def _react(self, entry: Entry, msg: Any) -> bool:
        """Apply `msg` to the widget, write its new state back and call its callbacks."""
        key, node, _, path = entry
        old = node.state
        new, events = node.react(msg)
        if old is not None and new is not old:
            if path is not None:
                clean = self.model is self._drawn or self._own_since_frame()
                self.model = set_path(self.model, path, new)
                self._own = (self.model, key) if clean else None
            else:
                self._views = {**self._views, key: new}
            node.state = new
        for name, value in events:
            fn = node.on.get(name)
            if fn is not None and not self._run_callback(fn, value if node.value is UNSET else node.value):
                return False
        return True

    # ------------------------------------------------------------ focus effects and screens

    def _focus_on(self, path: Hashable | None) -> None:
        if self._origin is not None:  # asked by a screen below: the focus it means is not on screen
            return
        if path is BACK:
            path = self._focus_before
        self._focus_before = self._focus
        self._focus, self._focus_started = path, True
        self._focus_inside = path is not None  # not drawn yet: it may name a sub-model (see `_settle_focus`)

    def _push(self, push: Push) -> None:
        self._screens.append(Screen(self.model, self.update, self.view, self._focus, self._focus_index,
                                    self._focus_started, self._focus_before, self._views, push.on_close,
                                    self._token, self._modal, self._owner()))
        self.model, self.view = push.model, push.view
        self.update = push.update if push.update is not None else Update()
        self._token, self._modal = object(), push.modal
        self._focus, self._focus_index, self._focus_started, self._views = None, 0, False, {}
        self._focus_before = None
        if push.focus is not None:
            self._focus, self._focus_inside = push.focus, True

    def _pop(self, value: Any) -> bool:
        if not self._screens:
            raise RuntimeError("pop: no screen was pushed")
        below = self._screens.pop()
        self.model, self.update, self.view = below.model, below.update, below.view
        self._focus, self._focus_index, self._focus_started = below.focus, below.focus_index, below.focus_started
        self._views, self._token, self._modal = below.views, below.token, below.modal
        self._focus_before = below.focus_before
        return below.on_close is None or self._deliver(below.opener, below.on_close, value)

    def _reply(self, value: Any) -> bool:
        """`Reply(value)` from the screen on top: its `on_close` runs with `value`, and it stays open."""
        below = self._screens[-1] if self._screens and self._origin is None else None
        return below is None or below.on_close is None or self._deliver(below.opener, below.on_close, value)

    def base_model(self) -> Any:
        """The model of the app itself (below any pushed screen)."""
        return self._screens[0].model if self._screens else self.model

    # ------------------------------------------------------------ footer

    def _hints(self, ctx: RenderContext) -> tuple[list[tuple[str, str]], frozenset[tuple[str, str]]]:
        """What `Footer()` shows: the active shortcuts, the focused widget's keys, the help and quit keys; and the
        shortcuts among them that the focused widget takes first, which the footer dims."""
        bindings = getattr(self.update, "bindings", None)
        node = ctx.focused
        if node is None:  # not drawn yet in this frame (the footer is above it): the one of the last frame
            entry = self._focused()
            node = self._fresh(entry) if entry is not None else None
        widget = list(node.hints) if node is not None else []
        if not callable(bindings):  # no shortcuts of its own: the App's keys do not join
            return widget, frozenset()
        pairs = list(bindings(self.model))
        if self.keys.theme:  # the App's own theme key, after the app's shortcuts
            _add_hint(pairs, self.keys.theme, "theme")
        typed = frozenset(pair for pair in _typed(node, pairs)  # shown and clickable, but the widget gets the key
                          if not self._kept(Key(key_from_label(pair[0]))))
        pairs += widget
        for key, what in self._last_hints():
            if not (node is not None and node.handles(Key(key))):
                _add_hint(pairs, key, what)
        return pairs, typed

    def _last_hints(self) -> list[tuple[str, str]]:
        """The quit and help keys, after the focused widget's (none in a dialog); help unless a shortcut has it."""
        if self._modal:
            return []
        out = [(self.keys.quit[0], "quit")] if self.keys.quit else []
        if self.keys.help and not self._shortcut(self.model, Key(self.keys.help)):
            out.append((self.keys.help, "help"))
        return out
