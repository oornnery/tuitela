"""Keep the look between runs: `App(..., settings="myapp")` loads it at start and saves it on each change.

    App(model, update, view, settings="myapp")                     # the user's config folder, myapp/look.json
    App(model, update, view, settings=Path("~/.myapp.json").expanduser())   # or a file of your own

Kept: the theme (by name), the border, the solid look and each widget default of `look.choices`. The file is JSON
read from disk, so every value is checked and what `look.set` would not accept (an unknown name, a wrong type) is
ignored, as is a missing, unreadable or malformed file. The write goes to a temp file in the same folder, then
`os.replace`: a failed write leaves the old file whole.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from .look import look
from .style import BORDERS
from .theme import THEMES

FILE = "look.json"
MAX_BYTES = 64 * 1024  # a look file is a few hundred bytes; a bigger one is not ours


def config_dir() -> Path:
    """The per-user config folder: %APPDATA% (Windows), ~/Library/Application Support (macOS), $XDG_CONFIG_HOME or
    ~/.config (elsewhere)."""
    home = Path.home()
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    if sys.platform == "darwin":
        return home / "Library" / "Application Support"
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    return Path(xdg) if os.path.isabs(xdg) else home / ".config"  # the spec: a relative value is ignored


def path(where: str | Path) -> Path:
    """A `Path` is the file itself; a `str` is an app name: one folder name inside the user's config folder."""
    if isinstance(where, Path):
        return where
    if not where or where in (".", "..") or "/" in where or "\\" in where or "\0" in where:
        raise ValueError(f"settings: use a Path, or an app name with no separators (got {where!r})")
    return config_dir() / where / FILE


def snapshot() -> dict[str, Any]:
    """What is kept: the current look, as JSON values. A theme made by hand (not in `THEMES`) is left out."""
    data: dict[str, Any] = {"border": look.border, "solid": look.solid}
    data.update({name: getattr(look, name) for name in look.choices})
    if look.theme.name in THEMES:
        data["theme"] = look.theme.name
    return data


def _valid(data: dict[str, Any]) -> dict[str, Any]:
    """The entries `look.set` accepts; the rest is dropped."""
    out: dict[str, Any] = {}
    for key, value in data.items():
        if key == "solid":
            ok = isinstance(value, bool)
        elif key == "theme":
            ok = isinstance(value, str) and value in THEMES
        elif key == "border":
            ok = isinstance(value, str) and value in BORDERS
        else:
            ok = isinstance(value, str) and key in look.choices and value in look.choices[key]
        if ok:
            out[key] = value
    return out


def load(file: Path) -> None:
    """Apply the saved look. A missing, unreadable or malformed file changes nothing."""
    try:
        with file.open("rb") as f:
            raw = f.read(MAX_BYTES + 1)
        data = json.loads(raw) if len(raw) <= MAX_BYTES else None
    except (OSError, ValueError):  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        return
    if isinstance(data, dict):
        look.set(**_valid(data))


def save(file: Path) -> None:
    """Write the look atomically. Raises OSError when it cannot; the old file stays as it was."""
    file.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=file.parent, prefix=f".{file.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(snapshot(), f, indent=2)
        os.replace(tmp, file)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
