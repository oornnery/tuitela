"""Campos de formulário: Input, TextArea, Checkbox, Switch e Button.

O valor e o cursor ficam no seu model; use `edit()` / `edit_area()` para aplicar teclas.
"""

from __future__ import annotations

from .buffer import Buffer
from .layout import Box, col, row, spacer
from .node import Component, Node, Rect, Text
from .style import REVERSE, Style, StyleLike
from .state import Field
from .syntax import highlight_line, put_spans
from .text import str_width

PLACEHOLDER = Style(fg="$muted")


def _cursor_cell(cell):
    fg, bg, fl = cell
    return (fg, bg, fl | REVERSE)


class Input(Node):
    """Campo de uma linha. `password=True` mostra • no lugar do texto; `prefix`/`suffix` ficam
    fixos dos lados (ex.: "R$ " e " ,00", ou um ícone)."""

    __slots__ = ("cursor", "focused", "password", "placeholder", "prefix", "suffix", "value")

    def __init__(self, value: str | Field, cursor: int | None = None, placeholder: str = "", *, focused: bool = True,
                 password: bool = False, prefix: str = "", suffix: str = "", style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        if isinstance(value, Field):  # Input(m.nome) com nome: Field
            value, cursor = value.value, value.cursor if cursor is None else cursor
        self.value = value
        self.cursor = len(value) if cursor is None else cursor
        self.placeholder = placeholder
        self.focused = focused
        self.password = password
        self.prefix = prefix
        self.suffix = suffix

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def render(self, buf: Buffer, rect: Rect) -> None:
        if rect.w <= 0 or rect.h <= 0:
            return
        if self.id is not None:
            buf.regions.append((self.id, rect))
        muted = (self.style | Style(fg="$muted")).cell
        pre, suf = str_width(self.prefix), str_width(self.suffix)
        if pre:
            buf.put(rect.x, rect.y, self.prefix, muted, rect)
        if suf and rect.w > pre + suf:
            buf.put(rect.x + rect.w - suf, rect.y, self.suffix, muted, rect)
        inner = Rect(rect.x + pre, rect.y, max(0, rect.w - pre - suf), 1)
        if inner.w > 0:
            self._render(buf, inner)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cs = self.style.cell
        if not self.value and self.placeholder:
            ph = (self.style | PLACEHOLDER).cell
            buf.put(rect.x, rect.y, self.placeholder, ph, rect)
            if self.focused:
                buf.put(rect.x, rect.y, self.placeholder[:1] or " ", _cursor_cell(ph), rect)
            return
        shown = "•" * len(self.value) if self.password else self.value
        offset = max(0, self.cursor - rect.w + 1)
        buf.put(rect.x, rect.y, shown[offset : offset + rect.w], cs, rect)
        if self.focused:
            ch = shown[self.cursor] if self.cursor < len(shown) else " "
            buf.put(rect.x + str_width(shown[offset : self.cursor]), rect.y, ch, _cursor_cell(cs), rect)


class TextArea(Node):
    """Texto com várias linhas e cursor. Rola para manter o cursor visível.

    `line_numbers=True` mostra o número das linhas; `language="python"` colore a sintaxe
    (veja `tela.syntax`). Juntos viram um editor de código simples.
    """

    __slots__ = ("cursor", "focused", "language", "line_numbers", "placeholder", "value")

    def __init__(self, value: str | Field, cursor: int | None = None, placeholder: str = "", *, focused: bool = True,
                 line_numbers: bool = False, language: str | None = None, style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        if isinstance(value, Field):  # Input(m.nome) com nome: Field
            value, cursor = value.value, value.cursor if cursor is None else cursor
        self.value = value
        self.cursor = len(value) if cursor is None else cursor
        self.placeholder = placeholder
        self.focused = focused
        self.line_numbers = line_numbers
        self.language = language

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, max(1, self.value.count("\n") + 1)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cs = self.style.cell
        lines = self.value.split("\n")
        cur_line = self.value.count("\n", 0, self.cursor)
        cur_col = self.cursor - (self.value.rfind("\n", 0, self.cursor) + 1)
        gutter = len(str(len(lines))) + 1 if self.line_numbers else 0
        if not self.value and self.placeholder:
            buf.put(rect.x + gutter, rect.y, self.placeholder, (self.style | PLACEHOLDER).cell, rect)
        width = max(1, rect.w - gutter)
        top = max(0, cur_line - rect.h + 1)
        left = max(0, cur_col - width + 1)
        num = (self.style | Style(fg="$muted")).cell
        for r, i in enumerate(range(top, min(len(lines), top + rect.h))):
            y = rect.y + r
            if gutter:
                buf.put(rect.x, y, str(i + 1).rjust(gutter - 1), num, rect)
            if self.language:
                spans = highlight_line(lines[i], self.language)
                put_spans(buf, rect.x + gutter, y, spans, self.style, left, width, rect)
            else:
                buf.put(rect.x + gutter, y, lines[i][left : left + width], cs, rect)
        if self.focused:
            line = lines[cur_line]
            ch = line[cur_col] if cur_col < len(line) else " "
            x = rect.x + gutter + str_width(line[left:cur_col])
            fg, bg, fl = buf.styles[(rect.y + cur_line - top) * buf.w + x] if x < buf.w else cs
            buf.put(x, rect.y + cur_line - top, ch, (fg, bg, fl | REVERSE), rect)


class _Toggle(Node):
    __slots__ = ("focused", "label", "on")

    def __init__(self, label: str, on: bool, focused: bool, style: StyleLike, layout: dict) -> None:
        super().__init__(style, **layout)
        self.label = label
        self.on = on
        self.focused = focused

    def _mark(self) -> tuple[str, StyleLike]:
        raise NotImplementedError

    def _measure(self, max_w: int) -> tuple[int, int]:
        mark, _ = self._mark()
        return str_width(mark) + (1 + str_width(self.label) if self.label else 0), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        mark, mark_style = self._mark()
        x = buf.put(rect.x, rect.y, mark, (self.style | mark_style).cell, rect)
        if self.label:
            label = self.style | (Style(fg="$primary", bold=True) if self.focused else Style())
            buf.put(x + 1, rect.y, self.label, label.cell, rect)


class Checkbox(_Toggle):
    """[✓] rótulo"""

    __slots__ = ()

    def __init__(self, label: str = "", checked: bool = False, *, focused: bool = False,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(label, checked, focused, style, layout)

    def _mark(self):
        return ("[✓]", "bold $success") if self.on else ("[ ]", "$muted")


class Switch(_Toggle):
    """━━● rótulo"""

    __slots__ = ()

    def __init__(self, on: bool = False, label: str = "", *, focused: bool = False,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(label, on, focused, style, layout)

    def _mark(self):
        return ("━━●", "bold $success") if self.on else ("●━━", "$muted")


class Button(Node):
    """Botão. variant: "primary", "default", "success", "warning" ou "error"."""

    __slots__ = ("focused", "label", "variant")

    def __init__(self, label: str, *, focused: bool = False, variant: str = "default",
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.label = label
        self.focused = focused
        self.variant = variant

    def _measure(self, max_w: int) -> tuple[int, int]:
        return str_width(self.label) + 4, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        color = "$border" if self.variant == "default" else f"${self.variant}"
        if self.focused:
            st = Style(fg="$bg", bg="$primary" if self.variant == "default" else color, bold=True)
        else:
            st = Style(fg="$fg", bg="$surface") if self.variant == "default" else Style(fg="$bg", bg=color)
        st = self.style | st
        line = Rect(rect.x, rect.y, rect.w, 1)
        buf.fill(line, " ", st.cell)
        free = rect.w - str_width(self.label)
        buf.put(rect.x + max(0, free // 2), rect.y, self.label, st.cell, line)


class FormField(Component):
    """Campo de formulário completo: rótulo, caixa (borda muda com foco ou erro), dica/erro e contador.

        FormField("E-mail", Input(m.email), hint="nunca compartilhamos", error=m.erro, focused=True,
                  required=True, counter=(len(m.email.value), 60))
    """

    __slots__ = ("counter", "error", "focused", "hint", "label", "required", "widget")

    def __init__(self, label: str, widget: Node, *, hint: str | None = None, error: str | None = None,
                 focused: bool = False, required: bool = False, counter: tuple[int, int] | None = None,
                 **layout) -> None:
        super().__init__(**layout)
        self.label = label
        self.widget = widget
        self.hint = hint
        self.error = error
        self.focused = focused
        self.required = required
        self.counter = counter

    def build(self) -> Node:
        color = "$error" if self.error else "$primary" if self.focused else "$border"
        label = Text((self.label, "bold" if self.focused else "$fg"), (" *" if self.required else "", "$error"))
        top = [label, spacer()]
        if self.counter is not None:
            used, limit = self.counter
            top.append(Text(f"{used}/{limit}", style="$error" if used > limit else "$muted"))
        parts = [row(*top), Box(self.widget, border=True, border_style=color, padding=(0, 1))]
        if self.error:
            parts.append(Text(f"✗ {self.error}", style="$error"))
        elif self.hint:
            parts.append(Text(self.hint, style="$muted"))
        return col(*parts)
