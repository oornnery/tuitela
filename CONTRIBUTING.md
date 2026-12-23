# Contributing to tuitela

tuitela is pure Python (3.10+) with no runtime dependencies. The development tools live in the dependency groups
of `pyproject.toml` and run with [uv](https://docs.astral.sh/uv/).

## Set up

```bash
uv sync --group dev                 # pytest, pytest-cov and taskipy
uv sync --group dev --group chat    # also the chat example's dependencies
```

## Checks

Run them all before you send a change. They must pass.

```bash
uv run --group chat task check    # everything below, in this order
uv run task lint                  # ruff, and complexipy: no function harder to read than 15 (cognitive complexity)
uv run task type                  # ty, and mypy as a second checker (the package only)
uv run task sec                   # bandit, and pip-audit: known vulnerabilities in the development dependencies
uv run --group chat task test     # every test, including the chat example
```

The commands and the pinned versions are in `[tool.taskipy.tasks]` of `pyproject.toml`.

`uv run --group dev pytest -q` runs the tests without the chat ones. `uv run --group dev pytest -q --cov` reports
coverage of `tuitela/` (the demo is left out).

Screen snapshots live in `tests/snapshots/`. To rewrite them after an intended visual change:

```bash
TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q
```

CI has one workflow per job: `lint.yml` runs the `lint`, `type` and `sec` tasks, and `test.yml` the tests on Linux,
Windows and macOS, the chat tests and the build of the package. `publish.yml` runs on a version tag.

Some choices are settled, so a change does not need to raise them again:

- The main branch is `main`; renaming it would break links and clones.
- `mypy` runs beside `ty`, and `complexipy` measures complexity.
- No automatic formatting (`ruff format`, `rumdl`): it would rewrite most files at once.
- No `tach`, `vulture` or `semgrep`.

[docs/log.md](docs/log.md) records what each work session did, and how it was checked.

## Branches

Work lands on `dev`, and pull requests target it. `main` holds what is released: it gets `dev` through a pull
request, and the version tag goes on `main`.

## Conventions

- **English** everywhere: names, docstrings, comments, error messages, UI text, tests.
- **Widgets are classes.** Subclass `Widget` (focus and callbacks), `Node` (drawing only) or `Component`
  (`build()` returns a tree). Layout containers are classes too (`Row`, `Col`, `Center`), one name each. No
  function name starts with an uppercase letter.
- **Imports at the top of the module**, never inside a function. Platform imports go under the
  `if os.name == "nt":` guard (see `tuitela/core/terminal.py`).
- **Immutable models.** State subclasses `Model` (a frozen dataclass) and changes with `.set()`. Use tuples, never
  change lists or dicts in place. Helpers: `set_at`, `insert_at`, `remove_at`, `move`, `clamp`.
- **Nodes never change once built.** A view returns new nodes; caches (`lazy`, `each`, measured heights) rely on a
  built node staying as it was. A node whose look depends on the clock asks for frames (`frame_now`) instead.
- **No lambdas in API usage.** Callbacks and shortcuts are named functions. Conditions are a field or property
  name (`when="editing"`); a complex one becomes a named `@property` on the model. Examples and the demo use no
  lambdas.
- **Short file names, grouped in folders.** One word per module; a folder instead of a prefix
  (`widgets/editor/modal.py`, not `modal_editor.py`). Widgets live in `tuitela/widgets/<group>/<name>.py` with the
  groups `input`, `data`, `feedback`, `frame`, `dialogs`, `effects` and `editor`.
- **Functions under 50 lines, files under 800**, nesting at most 4 levels. Split by responsibility.
- **Named constants** for limits, times and sizes.
- **Square, simple visuals.** The default border is `square`. No decoration for its own sake.
- **Theme tokens** (`$primary`, `$muted`, `$surface`, `$border`...) instead of hard-coded colors.
- **`__all__` only in `tuitela/__init__.py`**: it is the public API. Names load on first use through `_SOURCES`;
  a new public name goes in both the `TYPE_CHECKING` imports and `_SOURCES`. Effects and dialogs live in
  `tuitela/fx.py` (apps write `fx.toast(...)`), and the library-wide settings in `look`
  (`tuitela/render/look.py`).
- **No runtime dependencies.** Standard library only.
- **No legacy code.** When an API changes, the old one goes away in the same change, with its uses.
- **Comments say why**, not what. A shortcut with a known limit gets `# shortcut: <limit>, <when to upgrade>`.
- **Lines up to 120 columns.**
- **Conventional commits**: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `ci:`, `perf:`.

Prefer an option on an existing widget over a new widget.

## Adding a widget

A widget has two parts: a **state** that lives in the user's model, and a **node** (a `Widget` subclass) that
draws it and tells the App which messages it takes.

### The state

A `Model` subclass with:

- `handles(msg) -> bool`: True when it takes this message. It must accept any message type (keys, clicks, mouse
  moves, paste): read the key with `getattr(msg, "name", None)` or check with `isinstance`.
- `handle(msg)`: the new state, or `(new_state, events)`. `events` is a tuple of `(name, value)` pairs; the App
  calls the widget's `on_<name>` callback with each value: `(("submit", text),)` calls `on_submit(model, text)`.

Optional:

- `keeps = ("tab",)`: the state takes tab itself (a text area that indents, a terminal, a form that walks its
  fields). Without it, tab moves the focus.
- `open: bool`: while True the state gets every click and should take every key (a dropdown). A click outside
  closes it.
- `hints`: a tuple of `(key, label)` pairs, or a method that returns one. `Footer()` shows them while the widget has
  the focus.

### The node

Subclass `Widget` (`from tuitela.widget import Widget`):

- Constructor keyword arguments: `on_<event>=None`, `value=UNSET`, `key=None` (and `**layout`, which carries
  `focusable=`, `grow=`, `id=`...).
- Call `super().__init__(style, state=state, key=key, value=value, on={"pick": on_pick}, **layout)`.
- Implement `_measure(max_w) -> (w, h)` and `_render(buf, rect)`. Read `self.focused` in `_render`; the App sets
  it.
- Set `default_focus = True` if the widget should look focused when drawn without an App (inside a dialog).

Override only when needed:

- `handles(msg)`: default `self.state.handles(msg)`. Override it to take clicks on your own targets.
- `react(msg) -> (new_state, events)`: default applies `self.state.handle(msg)`.
- `wired()`: when the App routes messages to it (default: it has a state or a callback).
- `adopt(state)`: take the state the App keeps for this widget when it is not in the model (plain items, as
  `List` and `Viewport` do).
- `spot(rect)`: the part of it that a `Viewport` around it keeps in view, as `SequenceView` does with its marked
  step.
- `super().__init__(..., focusable=False)`: for scrollers that take the wheel but never the focus.
- A widget drawn inside another one (a form's field, a dialog's button) is drawn with `.pin(focused)`: it shows
  that look and the App leaves it out of its focus and routing.

Widgets over a plain value (`bool`, `int`, `str`) have `state=None`; their `react` returns
`(None, (("change", new_value),))`.

**Per-item clicks.** Set `own_targets = True`, register one region per item with the target
`(tag, i)` where `tag = self.id if self.id is not None else self`, and recognise `msg.target[0] == tag` in
`handles`.

**Animation.** A widget that animates calls `frame_now(buf, fps)` from `tuitela.widget` (as `Spinner`
does). It reads the App's clock and asks for the next frame; the user's model needs no frame counter.

A complete example, a star rating:

```python
from collections.abc import Callable, Hashable
from typing import Any

from tuitela import App, Click, Col, Footer, Model, Text
from tuitela.widget import Buffer, Rect, Widget
from tuitela.render.style import Style

STEPS = {"left": -1, "right": 1}
MAX_STARS = 5


class Rating(Model):
    """The state: lives in the user's model, changes only through `handle`."""

    stars: int = 0
    hints = (("←/→", "rate"), ("enter", "pick"))

    def handles(self, msg: Any) -> bool:
        return getattr(msg, "name", None) in (*STEPS, "enter")

    def handle(self, msg: Any):
        name = getattr(msg, "name", None)
        if name == "enter":
            return self, (("pick", self.stars),)  # the App calls on_pick(model, stars)
        return self.set(stars=max(0, min(MAX_STARS, self.stars + STEPS[name])))


class Stars(Widget):
    """Draws a `Rating`: ★★★☆☆. Keys go to the state; a click on a star rates and picks it."""

    own_targets = True  # it registers one click target per star, not the whole area

    def __init__(self, state: Rating, *, on_pick: Callable | None = None, key: Hashable | None = None,
                 **layout) -> None:
        super().__init__(None, state=state, key=key, on={"pick": on_pick}, **layout)

    def _tag(self) -> Hashable:
        return self.id if self.id is not None else self

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            target = msg.target
            return isinstance(target, tuple) and len(target) == 2 and target[0] == self._tag()
        return super().handles(msg)

    def react(self, msg: Any):
        if isinstance(msg, Click):
            stars = msg.target[1] + 1
            return self.state.set(stars=stars), (("pick", stars),)
        return super().react(msg)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, MAX_STARS), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lit = Style(fg="$warning", bold=self.focused).cell
        dim = Style(fg="$muted").cell
        for i in range(min(rect.w, MAX_STARS)):
            on = i < self.state.stars
            buf.put(rect.x + i, rect.y, "★" if on else "☆", lit if on else dim, rect)
            buf.regions.append(((self._tag(), i), Rect(rect.x + i, rect.y, 1, 1)))


class Review(Model):
    rating: Rating = Rating()
    picked: int = 0


def picked(m: Review, stars: int) -> Review:
    return m.set(picked=stars)


def view(m: Review):
    return Col(Stars(m.rating, on_pick=picked), Text(f"picked: {m.picked}"), Footer())


app = App(Review(), view)
```

`tuitela/widgets/data/list.py` (`List` and `ListState`) is the reference conversion; `widgets/input/select.py`
shows `open`, and `widgets/input/toggle.py` a widget over a plain value.

After adding a widget: export it in `tuitela/__init__.py`, add a test, and show it in the demo and, where it fits,
in an example.

## Tests

Tests mirror the package: `tests/core/`, `tests/render/`, `tests/layout/`, `tests/graphics/`,
`tests/widgets/<group>/`, `tests/demo/`, `tests/examples/`, `tests/perf/`. Snapshots live in `tests/snapshots/`.

Test behavior, not construction. Drive the whole App with `tuitela.testing.Tester`:

```python
t = Tester(App(Review(), view), (40, 8))
t.press("right", "right", "enter")
assert t.model.rating.stars == 2 and t.model.picked == 2
```

Use `render_to_string(node, w, h)` for a node alone and `assert_snapshot` for whole frames. Every new feature comes
with a test.

## The demo

The demo (`uv run tuitela`) is a gallery: each feature has a live example and its code.

```
tuitela/demo/
  app.py        the shell: sidebar, search, palette and routing to the open page
  page.py       the page contract: Page, Searched
  pages/        one folder per menu group (basics, input, data, visual, app), one page per file
    __init__.py the menu order (PAGES)
```

Each page module exports a `PAGE`: name, group, `about` text, initial state, its own `Update`, view and the sample
code. To add one:

1. Create `tuitela/demo/pages/<group>/<name>.py`, starting from a similar page.
2. Import it in `tuitela/demo/pages/__init__.py` and put its `PAGE` in the right place of `PAGES`.
3. Run `uv run tuitela` to look at it, and the tests in `tests/demo/`.
4. Rewrite the reference: `TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q tests/docs`. `docs/<group>.md`
   and the index in `docs/README.md` come from the pages (the module docstring, the sample and the image in
   `docs/images/pages/`: a GIF of the page in use, or an SVG still when nothing on it moves), so they are never
   edited by hand. `tests/docs` fails while a page has no image or a public node is in no sample.

New library features also land in the demo and, where it fits, in the chat example.
