"""Temas: paletas com nomes semânticos usadas pelos tokens de cor ("$primary", ...)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .style import use_palette


@dataclass(frozen=True, slots=True)
class Theme:
    name: str
    bg: str
    surface: str
    fg: str
    muted: str
    border: str
    primary: str
    secondary: str
    success: str
    warning: str
    error: str
    dark: bool = True

    def palette(self) -> dict[str, str]:
        d = asdict(self)
        del d["name"], d["dark"]
        return d


@dataclass(frozen=True, slots=True)
class SetTheme:
    """Mensagem que troca o tema. O App aplica e também repassa para o `update`."""

    theme: str | Theme


THEMES: dict[str, Theme] = {
    t.name: t
    for t in (
        Theme("tokyo-night", "#1a1b26", "#24283b", "#c0caf5", "#565f89", "#3b4261",
              "#7aa2f7", "#bb9af7", "#9ece6a", "#e0af68", "#f7768e"),
        Theme("catppuccin-mocha", "#1e1e2e", "#313244", "#cdd6f4", "#6c7086", "#45475a",
              "#89b4fa", "#cba6f7", "#a6e3a1", "#f9e2af", "#f38ba8"),
        Theme("gruvbox", "#282828", "#3c3836", "#ebdbb2", "#928374", "#504945",
              "#83a598", "#d3869b", "#b8bb26", "#fabd2f", "#fb4934"),
        Theme("nord", "#2e3440", "#3b4252", "#eceff4", "#7b88a1", "#434c5e",
              "#88c0d0", "#b48ead", "#a3be8c", "#ebcb8b", "#bf616a"),
        Theme("light", "#fafafa", "#ececf0", "#343b58", "#8990b3", "#c4c8da",
              "#2e7de9", "#9854f1", "#587539", "#8c6c3e", "#f52a65", dark=False),
    )
}

_current: Theme = THEMES["tokyo-night"]


def set_theme(theme: str | Theme) -> Theme:
    """Ativa um tema pelo nome ou objeto. Vale para o próximo frame."""
    global _current
    if isinstance(theme, str):
        if theme not in THEMES:
            raise ValueError(f"tema desconhecido: {theme!r} (opções: {', '.join(THEMES)})")
        theme = THEMES[theme]
    _current = theme
    use_palette(theme.palette())
    return theme


def current_theme() -> Theme:
    return _current


set_theme(_current)
