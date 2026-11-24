"""`Scope`: a part of the view that works on a sub-model.

    Scope(page_view(m.page), "page")             # callbacks inside get m.page and give back a new m.page
    Scope(view(m.states[i]), ("states", i))      # a path into tuples works too

Widgets drawn inside a Scope call their callbacks (`on_submit=save`, a timer's `on_done`...) with the sub-model at
`path`; the result (the sub-model, or (sub-model, cmd)) is written back at that path. Callbacks in the cmd
(`confirm(on_yes=...)`, `work(on_done=...)`, `load(on_done=...)`) get the sub-model too, and `focus("draft")`,
`key=` and the focus paths are relative to the scope. Scopes inside scopes add up.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Hashable
from dataclasses import dataclass, fields, is_dataclass, replace
from typing import Any

from ..core.effects import Call, Effect, FocusOn, Reply
from ..core.routing import is_cmd
from ..core.wiring import call, get_path, set_path
from ..render.buffer import Buffer
from ..render.node import UNSET, Child, Node, Rect, RenderContext, Widget, as_node, key_path

Path = tuple


@dataclass(frozen=True)
class Scoped:
    """A callback that works on the sub-model at `path` of the model it is called with."""

    fn: Callable
    path: Path

    def __call__(self, model: Any, value: Any = UNSET) -> Any:
        result = call(self.fn, get_path(model, self.path), value)
        if isinstance(result, tuple) and len(result) == 2 and is_cmd(result[1]):
            return set_path(model, self.path, result[0]), scope_cmd(result[1], self.path)
        return set_path(model, self.path, result)


@dataclass(frozen=True)
class _ScopedRun:
    """A cmd run in a thread whose answer (a `Call`, as `load` gives) belongs to the scope."""

    cmd: Callable
    path: Path

    def __call__(self) -> Any:
        result = self.cmd()
        return Call(Scoped(result.fn, self.path), result.value) if isinstance(result, Call) else result


def _rescope(obj: Any, path: Path) -> Any:
    """`obj` (an effect, a dialog, a `Reply`) with its callbacks scoped: `on_*` fields and the `Reply` it holds."""
    if not is_dataclass(obj) or isinstance(obj, type):
        return obj  # shortcut: a dialog that is not a dataclass keeps its callbacks unscoped; scope it if one appears
    changes = {}
    for f in fields(obj):
        value = getattr(obj, f.name)
        if f.name.startswith("on_") and callable(value) and not isinstance(value, Scoped):
            changes[f.name] = Scoped(value, path)
        elif isinstance(value, Reply) or (f.name == "dialog" and is_dataclass(value)):
            changes[f.name] = _rescope(value, path)
    return replace(obj, **changes) if changes else obj


def scope_cmd(cmd: Any, path: Path) -> Any:
    """A cmd returned inside a scope, made to work on the sub-model at `path`."""
    if isinstance(cmd, list):
        return [scope_cmd(c, path) for c in cmd]
    if isinstance(cmd, FocusOn):
        return FocusOn((*path, *cmd.path)) if isinstance(cmd.path, tuple) else cmd
    if isinstance(cmd, Effect):
        return _rescope(cmd, path)
    if callable(cmd) and not (inspect.iscoroutinefunction(cmd) or inspect.isasyncgenfunction(cmd)):
        return _ScopedRun(cmd, path)
    return cmd


class Scope(Node):
    """Draws `child`; its widgets' callbacks work on the sub-model at `path` (a field name, "a.b", or a tuple)."""

    __slots__ = ("child", "path")

    def __init__(self, child: Child, path: Hashable, **layout) -> None:
        super().__init__(**layout)
        self.child = as_node(child)
        found = key_path(path)
        self.path: Path = found if isinstance(found, tuple) else (found,)

    def _measure(self, max_w: int) -> tuple[int, int]:
        ctx = RenderContext.active
        if ctx is None:
            return self.child.measure(max_w)
        outer = ctx.scope
        ctx.scope = (*outer, *self.path)  # a widget with `key=` finds its kept state while it is measured
        try:
            return self.child.measure(max_w)
        finally:
            ctx.scope = outer

    def _render(self, buf: Buffer, rect: Rect) -> None:
        ctx = buf.ctx
        if ctx is None:
            self.child.render(buf, rect)
            return
        outer, widgets, calls = ctx.scope, len(buf.widgets), len(ctx.calls)
        ctx.scope = (*outer, *self.path)
        try:
            self.child.render(buf, rect)
        finally:
            scope, ctx.scope = ctx.scope, outer
        for entry in buf.widgets[widgets:]:
            _scope_widget(entry[1], scope)
        ctx.calls[calls:] = [(fn if isinstance(fn, Scoped) else Scoped(fn, scope), value)
                             for fn, value in ctx.calls[calls:]]


def _scope_widget(node: Widget, scope: Path) -> None:
    """The widget's callbacks work on the scope (an inner Scope already did it for its own)."""
    node.on = {name: fn if isinstance(fn, Scoped) else Scoped(fn, scope) for name, fn in node.on.items()}
