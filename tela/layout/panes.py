"""Painéis e camadas: SplitPane com divisor arrastável, Tooltip e Menu de contexto.

    split: SplitState = SplitState(id="split")                     # no model
    m.set(split=m.split.handle(msg))                                # no update (teclas, clique, arrasto, soltar)
    SplitPane(lista, detalhe, ratio=m.split.ratio, dragging=m.split.dragging, id="split")

    return m, menu(["Copiar", ("Colar", "ctrl+v"), None, "Sair"], tag="ctx", at=(x, y))
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Union

from ..core.effects import Cancelled, OpenDialog, Picked
from ..core.keys import Click, Key, MouseMove, Release
from ..core.state import Model, clamp
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Child, Node, Text, as_node
from ..render.style import Style, StyleLike
from ..render.text import str_width, truncate
from ..widgets.lists import Dropdown
from .box import Box

# ---------------------------------------------------------------- split pane

MIN_RATIO = 0.1
MAX_RATIO = 0.9
RATIO_STEP = 0.05
DIVIDER = 1  # largura (ou altura) do divisor, em células


class SplitState(Model):
    """Proporção do primeiro painel e se o divisor está sendo arrastado. O arrasto começa no clique
    sobre o divisor e termina quando o botão é solto (`Release`); terminais que perdem o `Release`
    ainda encerram no próximo movimento sem botão ou clique.

        split = SplitState(id="split"); m.set(split=m.split.handle(msg))
        SplitPane(a, b, ratio=m.split.ratio, dragging=m.split.dragging, id="split")
    """

    ratio: float = 0.5
    vertical: bool = False
    dragging: bool = False
    id: Hashable = "split"

    def __post_init__(self) -> None:
        object.__setattr__(self, "ratio", min(MAX_RATIO, max(MIN_RATIO, self.ratio)))

    def resize(self, delta: float) -> SplitState:
        return self.set(ratio=min(MAX_RATIO, max(MIN_RATIO, self.ratio + delta)))

    def _keys(self) -> dict[str, float]:
        less, more = ("ctrl+up", "ctrl+down") if self.vertical else ("ctrl+left", "ctrl+right")
        return {less: -RATIO_STEP, more: RATIO_STEP}

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Key):
            return msg.name in self._keys()
        if isinstance(msg, Click) and msg.target == (self.id, "divider"):
            return True
        return self.dragging and isinstance(msg, (Click, MouseMove, Release))

    def handle(self, msg: Any) -> SplitState:
        match msg:
            case Key(name=name) if name in self._keys():
                return self.resize(self._keys()[name])
            case Click(target=target):
                return self.set(dragging=target == (self.id, "divider"))
            case Release(x=x, y=y, target=target):  # soltou: vale a posição onde soltou e encerra
                return self.handle(MouseMove(x, y, "left", target)).set(dragging=False)
            case MouseMove(button=None):
                return self.set(dragging=False)
            case MouseMove(target=(target_id, "drag", float(ratio))) if self.dragging and target_id == self.id:
                return self.set(ratio=min(MAX_RATIO, max(MIN_RATIO, ratio)))
        return self


class SplitPane(Node):
    """Dois painéis com um divisor. Com `id`, o divisor é alvo `(id, "divider")`; durante o arrasto
    (`dragging=True`) a área toda vira alvos `(id, "drag", proporção)` para o `SplitState`.

        SplitPane(arquivos, editor, ratio=0.3, id="split")
    """

    __slots__ = ("dragging", "first", "ratio", "second", "vertical")

    def __init__(self, first: Child, second: Child, *, ratio: float = 0.5, vertical: bool = False,
                 dragging: bool = False, style: StyleLike = "$border", **layout) -> None:
        super().__init__(style, **layout)
        if not 0 <= ratio <= 1:
            raise ValueError(f"SplitPane: ratio precisa estar entre 0 e 1 (recebi {ratio})")
        self.first, self.second = as_node(first), as_node(second)
        self.ratio, self.vertical, self.dragging = ratio, vertical, dragging

    def _measure(self, max_w: int) -> tuple[int, int]:
        if self.vertical:
            _, h1 = self.first.measure(max_w)
            _, h2 = self.second.measure(max_w)
            return max_w, h1 + h2 + DIVIDER
        w1 = max(0, round((max_w - DIVIDER) * self.ratio))
        _, h1 = self.first.measure(w1)
        _, h2 = self.second.measure(max(0, max_w - w1 - DIVIDER))
        return max_w, max(h1, h2)

    def render(self, buf: Buffer, rect: Rect) -> None:
        if rect.w <= 0 or rect.h <= 0:
            return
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
        if self.id is not None:
            buf.regions.append(((self.id, "divider"), line))
            if self.dragging:
                self._drag_targets(buf, rect, size)

    def _divider_style(self) -> Style:
        return self.style | Style(fg="$primary", bold=True) if self.dragging else self.style

    def _drag_targets(self, buf: Buffer, rect: Rect, size: int) -> None:
        """Cada coluna (ou linha) vira um alvo com a proporção que ela representa."""
        for i in range(size):
            ratio = round(i / max(1, size - 1), 6)
            cell = Rect(rect.x, rect.y + i, rect.w, 1) if self.vertical else Rect(rect.x + i, rect.y, 1, rect.h)
            buf.regions.append(((self.id, "drag", ratio), cell))


# ---------------------------------------------------------------- tooltip


class Tooltip(Node):
    """Envolve um filho e, com `show=True`, mostra uma caixinha com `text` logo abaixo dele (ou acima).

        Tooltip(Button("Salvar"), "grava o arquivo (ctrl+s)", show=m.hover == "salvar")
    """

    __slots__ = ("child", "show", "text")

    def __init__(self, child: Child, text: str, *, show: bool, style: StyleLike = "$fg on $surface",
                 **layout) -> None:
        super().__init__(style, **layout)
        self.child, self.text, self.show = as_node(child), text, show

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self.child.render(buf, rect)
        if not self.show or not self.text:
            return
        _, child_h = self.child.measure(rect.w)
        label = Text(f" {self.text} ", wrap=False)
        buf.float(Dropdown(label, style=self.style), Rect(rect.x, rect.y + min(child_h, rect.h),
                                                          str_width(label.plain), 1))


# ---------------------------------------------------------------- menu de contexto


@dataclass(frozen=True)
class MenuItem:
    """Item de menu: rótulo, atalho mostrado à direita e se está desabilitado.

        MenuItem("Salvar", "ctrl+s"); MenuItem("Apagar", disabled=True)
    """

    label: str
    shortcut: str = ""
    disabled: bool = False


ItemLike = Union[str, tuple[str, str], MenuItem, None]  # None é um separador
SHORTCUT_GAP = 3  # espaço mínimo entre o rótulo e o atalho


def menu_item(item: ItemLike) -> MenuItem | None:
    """Normaliza um item: str, (rótulo, atalho), MenuItem ou None (separador)."""
    if item is None or isinstance(item, MenuItem):
        return item
    if isinstance(item, str):
        return MenuItem(item)
    if isinstance(item, tuple) and len(item) == 2:
        return MenuItem(item[0], item[1])
    raise ValueError(f"item de menu inválido: {item!r} (use str, (rótulo, atalho), MenuItem ou None)")


def _enabled(item: MenuItem | None) -> bool:
    return item is not None and not item.disabled


class MenuState(Model):
    """Itens do menu e o marcado. ↑/↓ (j/k) pulam separadores e itens desabilitados.

        ctx = MenuState(items=["Abrir", None, "Sair"]); ctx.handle(Key("down")).current.label == "Sair"
    """

    items: tuple = ()
    index: int = 0

    def __post_init__(self) -> None:
        items = tuple(menu_item(i) for i in self.items)
        usable = [i for i, item in enumerate(items) if _enabled(item)]
        if not usable:
            raise ValueError("menu precisa de pelo menos um item habilitado")
        object.__setattr__(self, "items", items)
        if not (0 <= self.index < len(items) and _enabled(items[self.index])):
            object.__setattr__(self, "index", usable[0])

    @property
    def current(self) -> MenuItem:
        return self.items[self.index]

    def move(self, delta: int) -> MenuState:
        i = self.index
        for _ in range(len(self.items)):
            i = (i + delta) % len(self.items)
            if _enabled(self.items[i]):
                return self.set(index=i)
        return self

    def to(self, index: int) -> MenuState:
        return self.set(index=index) if 0 <= index < len(self.items) and _enabled(self.items[index]) else self

    def handles(self, key: Key) -> bool:
        return key.name in ("up", "k", "down", "j")

    def handle(self, key: Key) -> MenuState:
        step = {"up": -1, "k": -1, "down": 1, "j": 1}.get(key.name)
        return self.move(step) if step is not None else self


class Menu(Node):
    """Menu vertical: separadores, itens desabilitados em cinza e atalhos à direita.
    Com `id`, cada item habilitado é alvo `(id, índice)`.

        Menu(m.ctx.items, m.ctx.index, id="ctx")
    """

    __slots__ = ("items", "selected")

    def __init__(self, items: Sequence[ItemLike], selected: int = 0, *, style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.items = tuple(menu_item(i) for i in items)
        self.selected = selected

    def _measure(self, max_w: int) -> tuple[int, int]:
        widths = [str_width(i.label) + (SHORTCUT_GAP + str_width(i.shortcut) if i.shortcut else 0)
                  for i in self.items if i is not None]
        return min(max_w, max(widths, default=0) + 2), len(self.items)

    def render(self, buf: Buffer, rect: Rect) -> None:
        for row, item in enumerate(self.items[: rect.h]):
            line = Rect(rect.x, rect.y + row, rect.w, 1)
            if item is None:
                buf.put(line.x, line.y, "─" * line.w, Style(fg="$border").cell, line)
                continue
            self._item(buf, line, item, row == self.selected and not item.disabled)
            if self.id is not None and not item.disabled:
                buf.regions.append(((self.id, row), line))

    def _item(self, buf: Buffer, line: Rect, item: MenuItem, on: bool) -> None:
        if on:
            base = self.style | Style(fg="$bg", bg="$primary", bold=True)
        else:
            base = self.style | (Style(fg="$muted", dim=True) if item.disabled else Style())
        buf.fill(line, " ", base.cell)
        short_w = str_width(item.shortcut)
        buf.put(line.x + 1, line.y, truncate(item.label, max(0, line.w - 2 - short_w)), base.cell, line)
        if item.shortcut:
            hint = base if on or item.disabled else base | Style(fg="$muted")
            buf.put(line.x + line.w - 1 - short_w, line.y, item.shortcut, hint.cell, line)


class _FloatAt(Node):
    """Tela inteira como alvo `(id, "backdrop")` e o filho flutuando em (x, y)."""

    __slots__ = ("at", "child")

    def __init__(self, child: Node, at: tuple[int, int], **layout) -> None:
        super().__init__(**layout)
        self.child, self.at = child, at

    def _render(self, buf: Buffer, rect: Rect) -> None:
        w, h = self.child.measure(rect.w)
        buf.float(self.child, Rect(self.at[0], self.at[1], w, h))


@dataclass(frozen=True)
class MenuDialog:
    state: MenuState
    tag: Hashable
    at: tuple[int, int]

    def _pick(self, index: int):
        return None, [Picked(self.tag, self.state.items[index].label)]

    def handle(self, ev: Any):
        match ev:
            case Key(name="enter" | " "):
                return self._pick(self.state.index)
            case Key(name="esc") | Click(target=("menu", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Key():
                return replace(self, state=self.state.handle(ev)), []
            case Click(target=("menu", int(i))):
                return self._pick(i)
            case MouseMove(target=("menu", int(i))):
                return replace(self, state=self.state.to(i)), []
        return self, []

    def view(self) -> Node:
        box = Box(Menu(self.state.items, self.state.index, id="menu"), border=True, border_style="$primary",
                  style=Style(bg="$surface"))
        return _FloatAt(box, self.at, id=("menu", "backdrop"))


def menu(items: Sequence[ItemLike], *, tag: Hashable = "menu", at: tuple[int, int] = (0, 0)) -> OpenDialog:
    """Menu de contexto flutuando em `at` (x, y). Responde Picked(tag, rótulo) ou Cancelled(tag)."""
    if len(at) != 2 or any(not isinstance(v, int) or v < 0 for v in at):
        raise ValueError(f"menu: at precisa ser (x, y) com inteiros >= 0 (recebi {at!r})")
    return OpenDialog(MenuDialog(MenuState(items=tuple(items)), tag, tuple(at)))
