"""`look`: the settings that change how every widget is drawn, in one place: the theme, the default border, the
solid look, the color mode and the default look of each widget that has several.

    look.set(theme="nord", border="rounded", solid=True, colors="256")
    look.set(tabs="pill", input="box", progress="segments", spinner="arc", grid="full", guides="bold")
    look.theme.name, look.border, look.solid, look.colors, look.tabs, look.input...
    look.choices["tabs"]    # ("line", "box", "pill"): the values each widget default accepts

A widget's own option wins: `Tabs(..., look="box")` stays a box whatever `look.tabs` says; left out (None), the
widget takes the library's when it is built. Inside an update, `fx.look(theme="nord", tabs="pill")` changes them as
an effect: the App applies it, draws the whole screen again and passes the `SetLook` message on to `update`.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import Any, get_args

from .options import (
    Border,
    ColorMode,
    InputLook,
    PaginatorKind,
    ProgressLook,
    SpinnerKind,
    TableGrid,
    TabsLook,
    TreeGuides,
)
from .style import color_mode, default_border, default_solid, set_border, set_color_mode, set_solid
from .theme import Theme, current_theme, set_theme


@dataclass(frozen=True, slots=True)
class Defaults:
    """The default look of each widget that has several; a widget's own option wins over it."""

    tabs: TabsLook = "line"  # Tabs(look=)
    input: InputLook = "plain"  # Input(look=)
    progress: ProgressLook = "bar"  # Progress(look=)
    spinner: SpinnerKind = "dots"  # Spinner(kind=)
    grid: TableGrid = "header"  # Table(grid=)
    guides: TreeGuides = "normal"  # Tree(guides=)
    paginator: PaginatorKind = "dots"  # Paginator(kind=)


_CHOICES: dict[str, tuple[str, ...]] = {  # what each default accepts, from the Literal types of options.py
    "tabs": get_args(TabsLook),
    "input": get_args(InputLook),
    "progress": get_args(ProgressLook),
    "spinner": get_args(SpinnerKind),
    "grid": get_args(TableGrid),
    "guides": get_args(TreeGuides),
    "paginator": get_args(PaginatorKind),
}
_defaults = Defaults()


def defaults() -> Defaults:
    """The widgets' default looks now. Widgets read it when built: one module global, cheap on every frame."""
    return _defaults


def set_defaults(**changes: str | None) -> None:
    """Change the widget defaults given (None leaves one as it is); an unknown value raises ValueError and changes
    nothing."""
    global _defaults
    given: dict[str, Any] = {name: value for name, value in changes.items() if value is not None}
    for name, value in given.items():
        if value not in _CHOICES[name]:
            raise ValueError(f"look: unknown {name} {value!r} (options: {', '.join(_CHOICES[name])})")
    if given:
        _defaults = replace(_defaults, **given)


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

    @property
    def choices(self) -> dict[str, tuple[str, ...]]:
        """What each widget default accepts: `look.choices["tabs"]` is `("line", "box", "pill")`. For a settings
        screen that lists them."""
        return dict(_CHOICES)  # a copy: changing it must not change what `look.set` accepts

    @property
    def tabs(self) -> TabsLook:
        """The look of `Tabs`: "line" (the default), "box" or "pill"."""
        return _defaults.tabs

    @property
    def input(self) -> InputLook:
        """The look of `Input`: "plain" (the default), "box", "underline" or "filled"."""
        return _defaults.input

    @property
    def progress(self) -> ProgressLook:
        """The look of `Progress`: "bar" (the default), "line" or "segments"."""
        return _defaults.progress

    @property
    def spinner(self) -> SpinnerKind:
        """The frames of `Spinner`: "dots" (the default), "line", "arc", "circle", "bounce", "grow", "pulse"..."""
        return _defaults.spinner

    @property
    def grid(self) -> TableGrid:
        """The lines of `Table`: "header" (the default), "none", "lines", "full" or "rounded"."""
        return _defaults.grid

    @property
    def guides(self) -> TreeGuides:
        """The guides of `Tree`: "normal" (the default), "bold", "double", "ascii" or "none"."""
        return _defaults.guides

    @property
    def paginator(self) -> PaginatorKind:
        """The kind of `Paginator`: "dots" (the default) or "numbers"."""
        return _defaults.paginator

    def set(self, *, theme: str | Theme | None = None, border: Border | None = None, solid: bool | None = None,
            colors: ColorMode | None = None, tabs: TabsLook | None = None,
            input: InputLook | None = None,  # noqa: A002  # the name of the widget, like the property
            progress: ProgressLook | None = None, spinner: SpinnerKind | None = None, grid: TableGrid | None = None,
            guides: TreeGuides | None = None, paginator: PaginatorKind | None = None) -> None:
        """Change what is given; the rest stays. Applies from the next frame (to the widgets built after it)."""
        set_defaults(tabs=tabs, input=input, progress=progress, spinner=spinner, grid=grid, guides=guides,
                     paginator=paginator)  # first: a wrong value raises before anything else changed
        if theme is not None:
            set_theme(theme)
        if border is not None:
            set_border(border)
        if solid is not None:
            set_solid(solid)
        if colors is not None:
            set_color_mode(colors)

    def __repr__(self) -> str:
        widgets = ", ".join(f"{f.name}={getattr(_defaults, f.name)!r}" for f in fields(Defaults))
        return (f"look(theme={self.theme.name!r}, border={self.border!r}, solid={self.solid}, colors={self.colors!r}, "
                f"{widgets})")


look = Look()


@dataclass(frozen=True, slots=True)
class SetLook:
    """Message that changes the look (what `fx.look` sends). The App applies it and passes it on to `update`."""

    theme: str | Theme | None = None
    border: Border | None = None
    solid: bool | None = None
    colors: ColorMode | None = None
    tabs: TabsLook | None = None
    input: InputLook | None = None
    progress: ProgressLook | None = None
    spinner: SpinnerKind | None = None
    grid: TableGrid | None = None
    guides: TreeGuides | None = None
    paginator: PaginatorKind | None = None

    def apply(self) -> None:
        given: dict[str, Any] = {f.name: getattr(self, f.name) for f in fields(self)}
        look.set(**given)
