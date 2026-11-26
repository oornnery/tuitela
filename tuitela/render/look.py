"""`look`: the settings that change how every widget is drawn, in one place: the theme, the default border, the
solid look and the color mode.

    look.set(theme="nord", border="rounded", solid=True, colors="256")
    look.theme.name, look.border, look.solid, look.colors

Inside an update, `fx.look(theme="nord")` changes them as an effect: the App applies it, draws the whole screen
again and passes the `SetLook` message on to `update`.
"""

from __future__ import annotations

from dataclasses import dataclass

from .options import Border, ColorMode
from .style import color_mode, default_border, default_solid, set_border, set_color_mode, set_solid
from .theme import Theme, current_theme, set_theme


class Look:
    """The library's look. There is one, `look`; read its properties and change them with `set`."""

    __slots__ = ()

    @property
    def theme(self) -> Theme:
        return current_theme()

    @property
    def border(self) -> Border:
        """The border of Panel, Modal, dialogs and `Box(border=True)`."""
        return default_border()

    @property
    def solid(self) -> bool:
        """Blocks of color for the widgets that have two looks (a widget's own `solid=` wins)."""
        return default_solid()

    @property
    def colors(self) -> ColorMode:
        """The color mode: "truecolor", "256", "16" or "none" (detected from the terminal at start)."""
        return color_mode()

    def set(self, *, theme: str | Theme | None = None, border: Border | None = None, solid: bool | None = None,
            colors: ColorMode | None = None) -> None:
        """Change what is given; the rest stays. Applies from the next frame."""
        if theme is not None:
            set_theme(theme)
        if border is not None:
            set_border(border)
        if solid is not None:
            set_solid(solid)
        if colors is not None:
            set_color_mode(colors)

    def __repr__(self) -> str:
        return f"look(theme={self.theme.name!r}, border={self.border!r}, solid={self.solid}, colors={self.colors!r})"


look = Look()


@dataclass(frozen=True, slots=True)
class SetLook:
    """Message that changes the look (what `fx.look` sends). The App applies it and passes it on to `update`."""

    theme: str | Theme | None = None
    border: Border | None = None
    solid: bool | None = None
    colors: ColorMode | None = None

    def apply(self) -> None:
        look.set(theme=self.theme, border=self.border, solid=self.solid, colors=self.colors)
