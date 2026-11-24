"""Themes: palettes with semantic names used by the color tokens ("$primary", ...).

Colors from the official palettes. Where the official one fails contrast (fg/bg >= 7, muted/bg >= 3,
primary/bg >= 4.5), the token uses another color from the same palette or the original slightly darker:
tokyo-night muted (#737aa2), light primary, solarized fg/muted/primary, latte primary (mauve)
and one-dark fg (#dcdfe4, the one-dark terminal white).
"""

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
    """Message that changes the theme. The App applies it and also passes it on to `update`."""

    theme: str | Theme


THEMES: dict[str, Theme] = {
    t.name: t
    for t in (
        Theme("tokyo-night", "#1a1b26", "#24283b", "#c0caf5", "#737aa2", "#3b4261",
              "#7aa2f7", "#bb9af7", "#9ece6a", "#e0af68", "#f7768e"),
        Theme("catppuccin-mocha", "#1e1e2e", "#313244", "#cdd6f4", "#6c7086", "#45475a",
              "#89b4fa", "#cba6f7", "#a6e3a1", "#f9e2af", "#f38ba8"),
        Theme("gruvbox", "#282828", "#3c3836", "#ebdbb2", "#928374", "#504945",
              "#83a598", "#d3869b", "#b8bb26", "#fabd2f", "#fb4934"),
        Theme("nord", "#2e3440", "#3b4252", "#eceff4", "#7b88a1", "#434c5e",
              "#88c0d0", "#b48ead", "#a3be8c", "#ebcb8b", "#bf616a"),
        Theme("light", "#fafafa", "#ececf0", "#343b58", "#8990b3", "#c4c8da",
              "#2959aa", "#9854f1", "#587539", "#8c6c3e", "#f52a65", dark=False),
        Theme("rose-pine", "#191724", "#1f1d2e", "#e0def4", "#908caa", "#403d52",
              "#c4a7e7", "#ebbcba", "#9ccfd8", "#f6c177", "#eb6f92"),
        Theme("dracula", "#282a36", "#44475a", "#f8f8f2", "#6272a4", "#6272a4",
              "#bd93f9", "#ff79c6", "#50fa7b", "#ffb86c", "#ff5555"),
        Theme("kanagawa", "#1f1f28", "#2a2a37", "#dcd7ba", "#727169", "#54546d",
              "#7e9cd8", "#957fb8", "#98bb6c", "#e6c384", "#e46876"),
        Theme("everforest", "#2d353b", "#343f44", "#d3c6aa", "#859289", "#475258",
              "#a7c080", "#7fbbb3", "#83c092", "#dbbc7f", "#e67e80"),
        Theme("solarized-dark", "#002b36", "#073642", "#eee8d5", "#839496", "#586e75",
              "#2aa198", "#268bd2", "#859900", "#b58900", "#dc322f"),
        Theme("solarized-light", "#fdf6e3", "#eee8d5", "#073642", "#657b83", "#93a1a1",
              "#1f6fb0", "#6c71c4", "#859900", "#b58900", "#dc322f", dark=False),
        Theme("catppuccin-latte", "#eff1f5", "#ccd0da", "#4c4f69", "#6c6f85", "#bcc0cc",
              "#8839ef", "#1e66f5", "#40a02b", "#df8e1d", "#d20f39", dark=False),
        Theme("one-dark", "#282c34", "#2c323c", "#dcdfe4", "#7f848e", "#3e4452",
              "#61afef", "#c678dd", "#98c379", "#e5c07b", "#e06c75"),
    )
}

_current: Theme = THEMES["tokyo-night"]


def set_theme(theme: str | Theme) -> Theme:
    """Activate a theme by name or object. Applies from the next frame."""
    global _current
    if isinstance(theme, str):
        if theme not in THEMES:
            raise ValueError(f"unknown theme: {theme!r} (options: {', '.join(THEMES)})")
        theme = THEMES[theme]
    _current = theme
    use_palette(theme.palette())
    return theme


def current_theme() -> Theme:
    return _current


set_theme(_current)
