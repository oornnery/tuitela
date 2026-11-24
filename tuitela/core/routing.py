"""The App's view state: focus, key/click routing to the widgets, callbacks and screens.

Routing order of a key: the dialog or screen on top (in `App._apply`), then the focused widget (if its state
handles the key; tab only when the state `keeps` it), then tab / shift+tab move the focus, then the app's update.
A click focuses the widget under the pointer and goes to it; an open dropdown (a focused state with `open`
true) gets every click until it closes. Paste goes to the focused widget, the wheel to the widget under it.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from contextlib import suppress
from dataclasses import dataclass
from functools import partial
from typing import Any

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import UNSET, Node, RenderContext, Widget
from .effects import Effect, confirm
from .keymap import key_label
from .keys import TAB_KEYS, Click, Key, MouseMove, Paste, Release, Scroll
from .update import UNHANDLED, Update
from .wiring import call, get_path, index, set_path

Entry = tuple[Hashable, Widget, Rect, Any]  # (key, node, rect, path) as registered on the Buffer
NOBODY = object()  # the focus of the screens below the top one: no widget there has it


def _no_update(model: Any, msg: Any) -> Any:
    return model


@dataclass(frozen=True)
class Screen:
    """A screen below the top one, kept while a pushed screen is open."""

    model: Any
    update: Callable
    view: Callable
    focus: Hashable | None
    focus_index: int
    focus_started: bool
    views: dict
    on_close: Callable | None  # of the screen pushed above this one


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


class Unwired(Node):
    """A dialog: drawn without the App's render context (its widgets look as they are told)."""

    __slots__ = ("child",)

    def __init__(self, child: Node) -> None:
        super().__init__()
        self.child = child

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        ctx = buf.ctx
        buf.ctx = None
        try:
            self.child.render(buf, rect)
        finally:
            buf.ctx = ctx


def is_cmd(x: Any) -> bool:
    return x is None or callable(x) or isinstance(x, (list, Effect))


class Quit(Exception):
    """Raise inside `update` (or use `quit` as a shortcut action) to end the app.

    `raise Quit(model)` ends it with that model as the final one (e.g. the choice the user just made).
    """


def _quit_confirmed(model: Any) -> Any:
    raise Quit


class Router:
    """Mixin of `App`: everything about widgets, focus and screens. The App provides `model`, `update`, `view`,
    `_last` (the last frame), `_run(fn, *args)` (call, take the result, False on Quit) and `quit_key`."""

    model: Any
    update: Callable
    view: Callable
    quit_key: str | None
    theme_key: str | None
    confirm_quit: bool
    _last: Buffer | None

    def _spawn(self, cmd: Any) -> None:
        raise NotImplementedError

    def _effect(self, eff: Any) -> None:
        raise NotImplementedError

    def _init_router(self) -> None:
        self._focus: Hashable | None = None
        self._focus_index = 0  # draw position of the focused widget: where focus goes if it disappears
        self._focus_started = False  # the first frame gives the focus to the first widget; blur() stays blurred
        self._focus_inside = False  # the focus asked by focus(path) is not checked against a frame yet
        self._views: dict = {}  # states of widgets whose state is not in the model (key -> state)
        self._screens: list[Screen] = []
        self._indexed: tuple[Any, dict] = (object(), {})
        self._pointer: tuple[int, int] | None = None  # where the mouse was last seen (hover: Tooltip)

    # ------------------------------------------------------------ update and callbacks

    def _update(self, model: Any, msg: Any) -> Any:
        """The app's update; an Update that does not handle the quit key quits (the default `q`)."""
        if not isinstance(self.update, Update):
            return self.update(model, msg)
        result = self.update.dispatch(model, msg)
        if result is not UNHANDLED:
            return result
        if self.quit_key and isinstance(msg, Key) and msg.name == self.quit_key and not self._ask_quit():
            raise Quit
        return model

    def _press(self, key: Key) -> bool:
        """A shortcut clicked on screen (the footer): an app shortcut goes to update even while a text field has
        the focus; the focused widget's own keys (its hints) go to the widget."""
        update = self.update
        if key.name == self.quit_key or (isinstance(update, Update) and update.has_shortcut(self.model, key)):
            return self._run(self._update, self.model, key)
        routed = self._route(key)
        return routed if routed is not None else self._run(self._update, self.model, key)

    def _ask_quit(self) -> bool:
        """Quit now (False: the app stops) or, with `confirm_quit`, ask first (True: the app goes on)."""
        if not self.confirm_quit:
            return False
        keys = ("ctrl+c",) if not self.quit_key else ("ctrl+c", self.quit_key)
        self._effect(confirm("Quit?", yes="Quit", on_yes=_quit_confirmed, also=keys))
        return True

    def _run(self, fn: Callable, *args: Any) -> bool:
        """Call update or a callback and take its result: the model, or (model, cmd). False when it quits."""
        try:
            result = fn(*args)
        except Quit as q:
            if q.args:
                self.model = q.args[0]
            return False
        if isinstance(result, tuple) and len(result) == 2 and is_cmd(result[1]):
            self.model, cmd = result
            self._spawn(cmd)
        else:
            self.model = result
        return True

    def _run_callback(self, fn: Callable, value: Any = UNSET) -> bool:
        return self._run(call, fn, self.model, value)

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
        return [Behind(s.view(s.model)) for s in self._screens]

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
        """The scrolling areas (not focusable widgets) around the focused widget, the innermost first."""
        rect = entry[2]
        return [e for e in reversed(self._entries())
                if not e[1].focusable and e is not entry and e[2].contains(rect.x, rect.y)]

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
        if entry is not None:
            node = self._fresh(entry)
            widget_keeps = "tab" in getattr(node, "keeps", ())
            keeps = name not in TAB_KEYS or widget_keeps or "tab" in getattr(node.state, "keeps", ())
            if keeps and node.handles(msg):
                return self._react(entry, msg)
            if name in TAB_KEYS and widget_keeps:  # a widget given keeps=("tab",) that does not use it: the app's
                return None
            for around in self._around(entry) if name not in TAB_KEYS else ():  # pgup/pgdn scroll the Viewport
                if self._fresh(around).handles(msg):
                    return self._react(around, msg)
        if name in TAB_KEYS and any(e[1].focusable for e in self._entries()):
            self._move_focus(TAB_KEYS[name])
            return True
        return None

    def _route_click(self, msg: Click) -> bool | None:
        entry = self._focused()
        if entry is not None:
            node = self._fresh(entry)
            if getattr(node.state, "open", False) is True and node.handles(msg):  # an open dropdown
                return self._react(entry, msg)
        under = self._under(msg.x, msg.y)
        if not under:  # a scrolling area or a split pane: it takes clicks on its own parts, not the focus
            for entry in self._under(msg.x, msg.y, focusable=False):
                if self._fresh(entry).handles(msg):
                    return self._react(entry, msg)
            return None
        entry = under[0]
        self._focus, self._focus_started = entry[0], True
        if self._fresh(entry).handles(msg):
            return self._react(entry, msg)
        return None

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
                self.model = set_path(self.model, path, new)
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
        self._focus, self._focus_started = path, True
        self._focus_inside = path is not None  # not drawn yet: it may name a sub-model (see `_settle_focus`)

    def _push(self, model: Any, view: Callable, update: Callable | None, on_close: Callable | None) -> None:
        self._screens.append(Screen(self.model, self.update, self.view, self._focus, self._focus_index,
                                    self._focus_started, self._views, on_close))
        self.model, self.view, self.update = model, view, update if update is not None else _no_update
        self._focus, self._focus_index, self._focus_started, self._views = None, 0, False, {}

    def _pop(self, value: Any) -> bool:
        if not self._screens:
            raise RuntimeError("pop: no screen was pushed")
        below = self._screens.pop()
        self.model, self.update, self.view = below.model, below.update, below.view
        self._focus, self._focus_index, self._focus_started = below.focus, below.focus_index, below.focus_started
        self._views = below.views
        return below.on_close is None or self._run_callback(below.on_close, value)

    def base_model(self) -> Any:
        """The model of the app itself (below any pushed screen)."""
        return self._screens[0].model if self._screens else self.model

    # ------------------------------------------------------------ footer

    def _hints(self, ctx: RenderContext) -> list[tuple[str, str]]:
        """What `Footer()` shows: the active shortcuts, the focused widget's keys and the default quit key."""
        bindings = getattr(self.update, "bindings", None)
        pairs = list(bindings(self.model)) if callable(bindings) else []
        if self.theme_key and callable(bindings):  # the App's own theme key, after the app's shortcuts
            label = key_label((self.theme_key,))
            if all(k != label for k, _ in pairs):
                pairs.append((label, "theme"))
        node = ctx.focused
        if node is None:  # not drawn yet in this frame (the footer is above it): the one of the last frame
            entry = self._focused()
            node = self._fresh(entry) if entry is not None else None
        hints: Any = getattr(node.state, "hints", ()) if node is not None else ()
        pairs += list(hints() if callable(hints) else hints)
        if self.quit_key and callable(bindings) and not (node is not None and node.handles(Key(self.quit_key))):
            label = key_label((self.quit_key,))
            if all(k != label for k, _ in pairs):
                pairs.append((label, "quit"))
        return pairs
