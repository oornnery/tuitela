"""Panes: SplitPane with a draggable divider and Tooltip (the context menu lives in `menu`).

    SplitPane(files, editor, ratio=0.3)                # drag the divider or ctrl+←/→ (focus inside): no app code
    SplitPane(files, editor, m.split)                  # a SplitPaneState in the model, when the app reads the ratio
    SplitPane(menu, page, ratio=0.2, maximum=0.4)      # the divider stops there: the menu never takes the page
    Tooltip(Button("Save", on_click=save), "writes the file (ctrl+s)")    # shows while the pointer is over it
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from ..core.keys import Click, Key, MouseMove, Release
from ..core.state import Model, clamp
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Child, Node, Text, Widget, as_node
from ..render.style import Style, StyleLike
from ..render.text import str_width
from ..widgets.input.select import Dropdown

# ---------------------------------------------------------------- split pane

MIN_RATIO = 0.1
MAX_RATIO = 0.9
RATIO_STEP = 0.05
DIVIDER = 1  # width (or height) of the divider, in cells


class SplitPaneState(Model):
    """Ratio of the first pane and whether the divider is being dragged. The drag starts on a click
    on the divider and ends when the button is released (`Release`); terminals that lose the `Release`
    still end it on the next movement without a button or on a click.

        split: SplitPaneState = SplitPaneState(0.3)                    # in the model: SplitPane(a, b, m.split)
        split: SplitPaneState = SplitPaneState(0.2, maximum=0.4)       # the first pane takes 40% at most

    `minimum` and `maximum` are the limits of the ratio, for the keys and the drag alike.
    """

    ratio: float = 0.5
    vertical: bool = False
    dragging: bool = False
    minimum: float = MIN_RATIO
    maximum: float = MAX_RATIO

    def __post_init__(self) -> None:
        if not 0 <= self.minimum <= self.maximum <= 1:
            raise ValueError(f"SplitPaneState: 0 <= minimum <= maximum <= 1 (got {self.minimum} and {self.maximum})")
        object.__setattr__(self, "ratio", self._inside(self.ratio))

    def _inside(self, ratio: float) -> float:
        return min(self.maximum, max(self.minimum, ratio))

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        return (("ctrl+↑/↓", "resize"),) if self.vertical else (("ctrl+←/→", "resize"),)

    def resize(self, delta: float) -> SplitPaneState:
        return self.set(ratio=self._inside(self.ratio + delta))

    def _keys(self) -> dict[str, float]:
        less, more = ("ctrl+up", "ctrl+down") if self.vertical else ("ctrl+left", "ctrl+right")
        return {less: -RATIO_STEP, more: RATIO_STEP}

    def handles(self, msg: Any, tag: Hashable = None) -> bool:
        """`tag`: the tag of the click targets of the SplitPane that draws it."""
        if isinstance(msg, Key):
            return msg.name in self._keys()
        if isinstance(msg, Click) and msg.target == (tag, "divider"):
            return True
        return self.dragging and isinstance(msg, (Click, MouseMove, Release))

    def handle(self, msg: Any, tag: Hashable = None) -> SplitPaneState:
        """`tag`: as in `handles`."""
        match msg:
            case Key(name=name) if name in self._keys():
                return self.resize(self._keys()[name])
            case Click(target=target):
                return self.set(dragging=target == (tag, "divider"))
            case Release(x=x, y=y, target=target):  # released: the release position counts and the drag ends
                return self.handle(MouseMove(x, y, "left", target), tag).set(dragging=False)
            case MouseMove(button=None):
                return self.set(dragging=False)
            case MouseMove(target=(target_id, "drag", float(ratio))) if self.dragging and target_id == tag:
                return self.set(ratio=self._inside(ratio))
        return self


class SplitPane(Widget):
    """Two panes with a divider.

        SplitPane(files, editor, ratio=0.3)            # the App keeps the ratio: drag the divider, or ctrl+←/→
        SplitPane(files, editor, m.split)              # (ctrl+↑/↓ when vertical) while the focus is inside
        SplitPane(top, bottom, vertical=True)
        SplitPane(menu, page, ratio=0.2, minimum=0.15, maximum=0.4)     # how far the divider goes

    `minimum` and `maximum` limit the first pane's share of the area (0.1 and 0.9 when left out); with a
    `SplitPaneState` of your own, the limits are the state's.

    The divider is the click target `(tag, "divider")` (the tag: the `id` if given, else the widget); while
    dragging, the whole area becomes `(tag, "drag", ratio)` targets.
    """

    __slots__ = ("dragging", "first", "limits", "ratio", "second", "vertical")
    own_targets = True

    def __init__(self, first: Child, second: Child, state: SplitPaneState | None = None, *, ratio: float = 0.5,
                 vertical: bool = False, minimum: float = MIN_RATIO, maximum: float = MAX_RATIO,
                 key: Hashable | None = None, style: StyleLike = "$border", **layout) -> None:
        if not 0 <= ratio <= 1:
            raise ValueError(f"SplitPane: ratio must be between 0 and 1 (got {ratio})")
        own = state if state is not None else SplitPaneState(ratio, vertical, minimum=minimum, maximum=maximum)
        # not focusable: the focus goes to the widgets inside; keys reach it while the focus is inside
        super().__init__(style, state=own, key=key, focusable=False, **layout)
        self.first, self.second = as_node(first), as_node(second)
        self.limits = (own.minimum, own.maximum)
        self._sync()

    def _sync(self) -> None:
        self.ratio, self.vertical, self.dragging = self.state.ratio, self.state.vertical, self.state.dragging

    def adopt(self, state: Any) -> None:
        if isinstance(state, SplitPaneState) and state.vertical == self.vertical:
            low, high = self.limits  # the view's limits win over the ones the kept state was made with
            same = (state.minimum, state.maximum) == self.limits
            self.state = state if same else state.set(minimum=low, maximum=high)
            self._sync()

    def handles(self, msg: Any) -> bool:
        return self.state.handles(msg, self._tag())

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        return self.state.handle(msg, self._tag()), ()

    def _measure(self, max_w: int) -> tuple[int, int]:
        if self.vertical:
            _, h1 = self.first.measure(max_w)
            _, h2 = self.second.measure(max_w)
            return max_w, h1 + h2 + DIVIDER
        w1 = max(0, round((max_w - DIVIDER) * self.ratio))
        _, h1 = self.first.measure(w1)
        _, h2 = self.second.measure(max(0, max_w - w1 - DIVIDER))
        return max_w, max(h1, h2)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        size = rect.h if self.vertical else rect.w
        cut = clamp(round((size - 1) * self.ratio), 0, max(0, size - DIVIDER))
        if self.vertical:
            a, line, b = (Rect(rect.x, rect.y, rect.w, cut), Rect(rect.x, rect.y + cut, rect.w, DIVIDER),
                          Rect(rect.x, rect.y + cut + DIVIDER, rect.w, rect.h - cut - DIVIDER))
            buf.put(line.x, line.y, "─" * line.w, self._divider_style().cell, rect)
        else:
            a, line, b = (Rect(rect.x, rect.y, cut, rect.h), Rect(rect.x + cut, rect.y, DIVIDER, rect.h),
                          Rect(rect.x + cut + DIVIDER, rect.y, rect.w - cut - DIVIDER, rect.h))
            for y in range(line.y, line.y + line.h):
                buf.put(line.x, y, "│", self._divider_style().cell, rect)
        self.first.render(buf, a)
        self.second.render(buf, b)
        tag = self._tag()
        buf.regions.append(((tag, "divider"), line))
        if self.dragging:
            self._drag_targets(buf, rect, size, tag)

    def _divider_style(self) -> Style:
        return self.style | Style(fg="$primary", bold=True) if self.dragging else self.style

    def _drag_targets(self, buf: Buffer, rect: Rect, size: int, tag: Hashable) -> None:
        """Each column (or row) becomes a target with the ratio it stands for."""
        for i in range(size):
            ratio = round(i / max(1, size - 1), 6)
            cell = Rect(rect.x, rect.y + i, rect.w, 1) if self.vertical else Rect(rect.x + i, rect.y, 1, rect.h)
            buf.regions.append(((tag, "drag", ratio), cell))


# ---------------------------------------------------------------- tooltip


class Tooltip(Node):
    """Wrap a child and show a small box with `text` right below it while the mouse pointer is over it
    (the App knows where the pointer is; terminals report it with `App(hover=True)`).

        Tooltip(Button("Save", on_click=save), "writes the file (ctrl+s)")
        Tooltip(Button("Save"), "writes the file", show=m.hover == "save")     # or say when it shows
    """

    __slots__ = ("child", "show", "text")

    def __init__(self, child: Child, text: str, *, show: bool | None = None, style: StyleLike = "$fg on $surface",
                 **layout) -> None:
        super().__init__(style, **layout)
        self.child, self.text, self.show = as_node(child), text, show

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _hovered(self, buf: Buffer, rect: Rect) -> bool:
        pointer = buf.ctx.pointer if buf.ctx is not None else None
        if pointer is None:
            return False
        x, y = pointer
        return rect.contains(x, y)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self.child.render(buf, rect)
        show = self._hovered(buf, rect) if self.show is None else self.show
        if not show or not self.text:
            return
        _, child_h = self.child.measure(rect.w)
        label = Text(f" {self.text} ", wrap=False)
        buf.float(Dropdown(label, style=self.style), Rect(rect.x, rect.y + min(child_h, rect.h),
                                                          str_width(label.plain), 1))
