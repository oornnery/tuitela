"""Tour files: the steps of a recorded tour as plain data (TOML), so docs can be recorded again with one command.

    uv run tuitela tour docs/tours/todo.toml

    app = "../../examples/todo.py:Todos"   # a .py file or a module, and a name in it
    size = [60, 16]
    cast = "todo.cast"                     # svg = "todo.svg", gif = "todo.gif" (needs `agg`)
    steps = [{ click = "draft" }, { type = "buy milk" }, { press = "enter" }, { wait_for = "1/3 done" }]

    [tour]                                 # the pace: Tour(typing=..., step=..., pointer=..., captions=...)
    step = 0.6

The name after the colon is an `App`, a function that returns one, or the model's class: a model it returns
becomes `App(model, module.update, module.view)`. Steps: `type`, `press` (a key or a list), `click` and `hover` (a
target: a string, or a list for a tuple such as `["todos", 0]`), `wait_for` (a text), `pause` (seconds) and
`screenshot` (a path). Output paths are relative to the tour file's folder (or the `out` folder) and must stay in
it or in the current folder.

The file is checked as data before anything runs, and nothing in it is evaluated. Importing the app it names is the
one place code runs: a tour file is as trusted as the module it points to.
"""

from __future__ import annotations

import dataclasses
import importlib
import importlib.util
import sys
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from ..render.cast import MAX_CELLS, cast_to_svg, export_gif
from .app import App
from .pilot import Pilot, Tour

if sys.version_info >= (3, 11):
    import tomllib

SIZE = (80, 24)  # the screen when the file names none
KEYS = frozenset({"app", "size", "cast", "svg", "gif", "steps", "tour"})
TOUR_FIELDS = {f.name: f.default for f in dataclasses.fields(Tour)}

Step = tuple[str, Any]


class TourError(ValueError):
    """A tour file that cannot run, with where: the key, or the step's number."""


@dataclass(frozen=True)
class TourFile:
    """A checked tour file: what to run, at what pace, the steps and the files to write."""

    path: Path
    app: str
    size: tuple[int, int]
    pace: Tour
    cast: Path
    svg: Path | None
    gif: Path | None
    steps: tuple[Step, ...]

    @property
    def outputs(self) -> tuple[Path, ...]:
        """Every file the tour writes: the cast, the SVG and GIF of it, then the screenshots."""
        shots = tuple(arg for kind, arg in self.steps if kind == "screenshot")
        return tuple(p for p in (self.cast, self.svg, self.gif) if p is not None) + shots


def _text(value: Any) -> str:
    if not isinstance(value, str):
        raise TypeError("a text")
    return value


def _keys(value: Any) -> tuple[str, ...]:
    keys = (value,) if isinstance(value, str) else value
    if not (isinstance(keys, (tuple, list)) and keys and all(isinstance(k, str) and k for k in keys)):
        raise TypeError("a key name or a list of them")
    return tuple(keys)


def _target(value: Any) -> str | tuple:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value and all(isinstance(v, (str, int)) for v in value):
        return tuple(value)
    raise TypeError('a target: a string, or a list of strings and numbers such as ["todos", 0]')


def _seconds(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise TypeError("seconds, 0 or more")
    return float(value)


def _path(value: Any, out: Path) -> Path:
    """An output path: relative to `out`, and inside it or the current folder once links are resolved."""
    if not (isinstance(value, str) and value):
        raise TypeError("a path")
    path = (out / value).resolve()
    if not any(path.is_relative_to(root.resolve()) for root in (out, Path.cwd())):
        raise TypeError(f"a path inside {out} or the current folder, and {value!r} is outside")
    return path


STEPS = {"type": _text, "press": _keys, "click": _target, "hover": _target, "wait_for": _text, "pause": _seconds}


def _step(n: int, raw: Any, out: Path) -> Step:
    if not (isinstance(raw, dict) and len(raw) == 1):
        raise TourError(f"step {n}: a step is a table with one key, such as {{ press = \"enter\" }}")
    ((kind, value),) = raw.items()
    check = partial(_path, out=out) if kind == "screenshot" else STEPS.get(kind)
    if check is None:
        raise TourError(f"step {n}: unknown step {kind!r} (known: {', '.join([*STEPS, 'screenshot'])})")
    try:
        return kind, check(value)
    except TypeError as exc:
        raise TourError(f"step {n}: {kind} takes {exc}") from None


def _size(value: Any) -> tuple[int, int]:
    ok = isinstance(value, list) and len(value) == 2
    if not (ok and all(isinstance(v, int) and not isinstance(v, bool) and 0 < v <= MAX_CELLS for v in value)):
        raise TourError(f"size takes [columns, rows], whole numbers from 1 to {MAX_CELLS}")
    return value[0], value[1]


def _pace(table: Any) -> Tour:
    if not isinstance(table, dict):
        raise TourError("[tour] must be a table")
    for name, value in table.items():
        if name not in TOUR_FIELDS:
            raise TourError(f"[tour]: unknown key {name!r} (known: {', '.join(TOUR_FIELDS)})")
        if isinstance(TOUR_FIELDS[name], bool) and not isinstance(value, bool):
            raise TourError(f"[tour]: {name} takes true or false")
    try:
        return Tour(**table)
    except ValueError as exc:
        raise TourError(f"[tour]: {exc}") from None


def _toml(path: Path) -> dict[str, Any]:
    if sys.version_info >= (3, 11):
        try:
            with path.open("rb") as f:
                return tomllib.load(f)
        except tomllib.TOMLDecodeError as exc:
            raise TourError(f"{path} is not valid TOML: {exc}") from None
    raise TourError("tour files need Python 3.11 or newer (tomllib); this is Python "
                    f"{sys.version_info[0]}.{sys.version_info[1]}")


def _load(path: Path) -> dict[str, Any]:
    data = _toml(path)
    unknown = sorted(set(data) - KEYS)
    if unknown:
        raise TourError(f"unknown key {unknown[0]!r} (known: {', '.join(sorted(KEYS))})")
    missing = [key for key in ("app", "cast", "steps") if key not in data]
    if missing:
        raise TourError(f"missing key {missing[0]!r}")
    return data


def _output(data: dict[str, Any], key: str, folder: Path) -> Path:
    try:
        return _path(data[key], folder)
    except TypeError as exc:
        raise TourError(f"{key} takes {exc}") from None


def read_tour(path: str | Path, out: str | Path | None = None) -> TourFile:
    """Read and check a tour file; `out` is the folder outputs are relative to (the file's folder by default).
    Raises `TourError` naming the key or the step that is wrong."""
    path = Path(path)
    data = _load(path)
    folder = path.parent if out is None else Path(out)
    app = data["app"]
    if not (isinstance(app, str) and ":" in app.strip(":")):
        raise TourError('app takes "file.py:name" or "module:name"')
    if not isinstance(data["steps"], list):
        raise TourError("steps takes a list of tables, such as [{ press = \"enter\" }]")
    svg, gif = (_output(data, key, folder) if key in data else None for key in ("svg", "gif"))
    return TourFile(path=path, app=app, size=_size(data["size"]) if "size" in data else SIZE,
                    pace=_pace(data.get("tour", {})), cast=_output(data, "cast", folder), svg=svg, gif=gif,
                    steps=tuple(_step(n, raw, folder) for n, raw in enumerate(data["steps"], 1)))


def _module(tour: TourFile, name: str) -> Any:
    """Import the app's module: a .py file relative to the tour file, or a module on the import path."""
    if not name.endswith(".py"):
        try:
            return importlib.import_module(name)
        except ModuleNotFoundError as exc:
            raise TourError(f"app: cannot import {name!r}: {exc}") from None
    file = (tour.path.parent / name).resolve()
    if not file.is_file():
        raise TourError(f"app: no such file {file}")
    spec = importlib.util.spec_from_file_location(f"tour_{file.stem}", file)
    if spec is None or spec.loader is None:
        raise TourError(f"app: cannot load {file}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses and pickling look the module up by name
    spec.loader.exec_module(module)
    return module


def build_app(tour: TourFile) -> App:
    """The App the tour names; this imports its module, which runs its code."""
    name, _, attr = tour.app.rpartition(":")
    module = _module(tour, name)
    if not hasattr(module, attr):
        raise TourError(f"app: {name} has no {attr!r}")
    made = getattr(module, attr)
    if not (isinstance(made, App) or callable(made)):
        raise TourError(f"app: {attr} is neither an App nor something to call (a function, the model's class)")
    made = made if isinstance(made, App) else made()
    if isinstance(made, App):
        return made
    if not (hasattr(module, "update") and hasattr(module, "view")):
        raise TourError(f"app: {attr} is not an App and {name} has no update and view to build one")
    return App(made, module.update, module.view)


async def _do(pilot: Pilot, n: int, kind: str, arg: Any) -> None:
    """Step `n`; a target that is not on screen or a text that never shows up fails with the step's number."""
    try:
        if kind == "press":
            await pilot.press(*arg)
        elif kind == "screenshot":
            pilot.screenshot(arg)
        else:
            await getattr(pilot, kind)(arg)
    except (AssertionError, TimeoutError) as exc:
        raise TourError(f"step {n} ({kind}): {exc}") from None


async def _play(steps: tuple[Step, ...], pilot: Pilot) -> None:
    for n, (kind, arg) in enumerate(steps, 1):
        await _do(pilot, n, kind, arg)


def run_tour(tour: TourFile, app: App | None = None) -> Any:
    """Record the tour headless at its pace and write its files; returns the final model. Takes real time: the
    cast keeps the pace. `app` defaults to `build_app(tour)`."""
    app = build_app(tour) if app is None else app
    for path in tour.outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
    app.record = tour.cast
    final = app.run(autopilot=partial(_play, tour.steps), headless=True, size=tour.size, tour=tour.pace)
    if tour.svg is not None:
        tour.svg.write_text(cast_to_svg(tour.cast), encoding="utf-8")
    if tour.gif is not None:
        export_gif(tour.cast, tour.gif)
    return final
