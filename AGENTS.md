# AGENTS.md

Instructions for AI coding agents working in this repository. People should read
[CONTRIBUTING.md](CONTRIBUTING.md) first; this file is the short, strict version of it plus what an agent tends to
get wrong. When the two disagree, CONTRIBUTING.md wins and this file should be fixed.

## What this is

tuitela is a terminal UI library for Python 3.10+, pure Python, with no runtime dependencies, published on PyPI as
`tuitela`. It follows the Elm architecture: an immutable model, an `update` that turns messages into the next
model, and a `view` that returns a tree of nodes. Widgets receive their state straight from the model and the App
wires them by identity, so apps have no binding code. The README explains the concepts; read it before changing
public behavior.

## Layout

```
tuitela/__init__.py   the public API: __all__, lazy loading through _SOURCES
tuitela/core/         App (app.py; draw.py builds and writes its frames), Model and Field, Update, effects, workers,
                      keys, focus routing, pilot, terminal drivers
tuitela/render/       Node, Text, Row/Col, Style, themes, buffer and diff, markup, animation, syntax, SVG/ANSI export
tuitela/layout/       Align/Center/Wrap (stack), Grid, Dock, Fit, Box/Panel, Viewport, SplitPane, overlay, menu, Scope
tuitela/widgets/      input, data, feedback, frame, dialogs, effects, editor (folders) and terminal.py
tuitela/graphics/     Canvas, Plot, Image, QRCode, diagrams, node editor
tuitela/demo/         the gallery (`uv run tuitela`): app.py is the shell, pages/<group>/<name>.py one page each
tuitela/testing.py    Tester and assert_snapshot
examples/             counter, todo, pomodoro, countdown, explorer, monitor, editor, pipeline, terminal, mux,
                      inline, stress, snake, merge, blocks, chat (the chat needs the `chat` dependency group)
tests/                mirrors the package; snapshots in tests/snapshots/
docs/                 the gallery (README.md), the reference (one file per demo group) and their images
skills/tuitela/       the skill for agents that write apps with tuitela (`npx skills add oornnery/tuitela`)
```

## Conventions

These are enforced in review. CONTRIBUTING.md has the reasons and examples.

- English everywhere: names, docstrings, comments, error messages, UI text, tests.
- Widgets are classes: subclass `Widget` (focus and callbacks), `Node` (drawing only) or `Component` (`build()`
  returns a tree). Layout containers are classes too (`Row`, `Col`, `Center`), one name each. No function name
  starts with an uppercase letter.
- Immutable models: state subclasses `Model` and changes with `.set()`. Tuples, never lists or dicts changed in
  place. Use `set_at`, `insert_at`, `remove_at`, `move`, `clamp`.
- A view returns a tree, or yields its nodes (a column) and fills containers with `with Row(...):`. `with` works
  only inside a view that yields; a container takes children as arguments or from its block, never both.
- No lambdas in API usage. Callbacks and shortcuts are named functions; per-item actions use `value=`; extra
  context uses `functools.partial` with keyword arguments. Conditions are a field or property name
  (`when="editing"`); a complex one is a named `@property`. Examples and the demo contain no lambdas.
- Imports at the top of the module, never inside a function. Platform imports go under `if os.name == "nt":`.
- Short file names: one word per module, folders instead of prefixes (`widgets/editor/modal.py`, not
  `modal_editor.py`).
- Functions under 50 lines, files under 800, nesting at most 4 levels. Lines up to 120 columns. Cognitive
  complexity at most 15 per function (`complexipy`); a function kept whole because splitting it made frames
  slower says so beside a `# complexipy: ignore`.
- Named constants for limits, times and sizes. No magic numbers.
- Theme tokens (`$primary`, `$muted`, `$surface`, `$border`...) instead of hard-coded colors. Square borders by
  default; no decoration for its own sake.
- No runtime dependencies: standard library only. Development tools live in dependency groups.
- No legacy code and no compatibility shims: when an API changes, the old one goes away in the same change,
  together with its uses in the package, the examples, the demo, the tests and the READMEs.
- Comments say why, not what. A shortcut with a known limit gets `# shortcut: <limit>, <when to upgrade>`.
- `__all__` lives only in `tuitela/__init__.py`. A new public name goes in both the `TYPE_CHECKING` imports and
  `_SOURCES`. A new effect or dialog goes in `tuitela/fx.py` instead (its `TYPE_CHECKING` imports and `_SOURCES`),
  so apps reach it as `fx.<name>`. A library-wide setting is a property of `look` (`tuitela/render/look.py`).
- Prefer an option on an existing widget over a new widget.

## Protocols

### A widget state

A `Model` subclass that lives in the user's model:

- `handles(msg) -> bool`: True when it takes this message. It must accept any message type; read the key with
  `getattr(msg, "name", None)` or check with `isinstance`.
- `handle(msg)`: the new state, or `(new_state, events)` where `events` is a tuple of `(name, value)` pairs. The
  App calls the widget's `on_<name>` callback with each value.
- Optional: `keeps = ("tab",)` to take tab itself; `open: bool` to take every key and click while open (a
  dropdown); `hints`, a tuple of `(key, label)` pairs or a method returning one, shown by `Footer()` while the
  widget has the focus.

### A widget node

A `Widget` subclass (`from tuitela.widget import Widget`):

- Keyword arguments `on_<event>=None`, `value=UNSET`, `key=None` and `**layout`; call
  `super().__init__(style, state=state, key=key, value=value, on={"pick": on_pick}, **layout)`.
- Implement `_measure(max_w) -> (w, h)` and `_render(buf, rect)`; read `self.focused` in `_render`.
- Override `handles`, `react`, `wired`, `adopt` or `spot` (the part a `Viewport` keeps in view) only when needed.
  Widgets over a plain value have `state=None` and `react` returns `(None, (("change", new_value),))`.
- Per-item clicks: `own_targets = True`, one region per item with the target `(tag, i)`.
- Animation: call `frame_now(buf, fps)` (`tuitela.widget`); never add a frame counter to the model.
- Nodes never change once built. A view returns new nodes; `lazy`, `each` and measured heights rely on it.

`tuitela/widgets/data/list.py` is the reference widget, `widgets/input/select.py` shows `open` and
`widgets/input/toggle.py` a widget over a plain value. A new widget is exported in `tuitela/__init__.py`, tested,
shown in the demo and, where it fits, in an example (and in the chat example for library features it can use).

## How to work

Test first: write the failing test, make it pass, then clean up. Test behavior through the whole App, not
construction:

```python
from tuitela import App
from tuitela.testing import Tester, assert_snapshot

t = Tester(App(Review(), view), (40, 8))
t.press("right", "right", "enter")
assert t.model.rating.stars == 2
```

- `Tester` drives focus, widgets, dialogs and toasts: `press`, `type`, `click(target)`, `scroll`, `paste`, `drag`,
  `hover`, `resize`, `send`. `t.tick()` fires active timers once; `Tester(app, cmds=True)` runs thread cmds and
  `work` inline.
- `Tester.batch(*msgs)` applies messages read together, as one terminal read; use it for bugs that only show
  with key bursts.
- `render_to_string(node, w, h)` for a node alone; `assert_snapshot(app_or_node, w, h, path)` for whole frames.
  A missing snapshot fails. After an intended visual change, rewrite them with
  `TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q` and look at the diff before committing.
- Tests mirror the package (`tests/core/`, `tests/widgets/<group>/`, `tests/demo/`, `tests/examples/`...).
- `docs/<group>.md` and the index in `docs/README.md` are written from the demo pages (the module docstring, the
  sample, the image). After changing a page, rewrite them with
  `TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q tests/docs`; never edit them by hand. A new page needs
  its image in `docs/images/pages/` (a GIF of it in use, or an SVG still when nothing on it moves), and every
  public node must be in some page's sample.

## Checks

All of these must pass before a commit:

```bash
uv run --group dev --group chat pytest -q              # every test, including the chat example
uvx ruff check                                         # lint
uvx ty@0.0.108 check                                   # types (package, examples, tests); pinned, as in CI
uvx mypy@2.4.1                                         # types again, with a second checker (the package only)
uvx bandit -c pyproject.toml -r tuitela examples -ll   # security lint
uvx complexipy@9.0.0 -q                                # no function harder to read than 15 (cognitive complexity)
```

## Performance

- Measure before and after any change to rendering, layout, diffing or routing (`TUITELA_PROFILE=1` on a real
  app). A change that makes frames slower needs a reason.
- Built nodes never change; caches depend on it.
- Large data draws only what is visible (`List`, `Table`, `Tree`, `Log`, `Viewport`, the editor). Keep it that
  way: no work proportional to the whole data per frame.
- `import tuitela` loads almost nothing. Do not import heavy modules at package import time.

## Security

- No control character from data reaches the terminal. `Buffer.put` draws C0, DEL and C1 characters as visible
  pictures; do not write raw strings to the terminal around it. Links pass through `safe_link` (only `http`,
  `https` and `mailto`, control characters removed).
- Explorer: every create, rename and delete goes through `guarded` and `checked_name` in
  `examples/explorer/files.py`: the path stays under the opened folder (links resolved), names are one path
  component, nothing is replaced.
- Editor: writes are atomic (a temp file in the same folder, then a rename).
- Chat: the API key comes only from `OPENROUTER_API_KEY`. File and shell tools work only inside the project
  folder; `@` mentions refuse secrets (`.env`, keys, SSH files) and paths outside the project, also after
  following links. Writes and commands go through the permission dialog, `read-only` by default.
  The agent's notes about a project stay in the chat's state folder, never in the project; in `read-only` they ask too.
- Subprocesses take argv lists, never a shell string. No secrets in code, tests or snapshots.

## Commits and docs

- Work lands on `dev`; `main` gets it by pull request, and releases are tagged on `main`.
- Conventional commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `ci:`, `perf:`. Commit only
  when asked.
- A user-facing change updates `README.md`, `README.pt-BR.md` (the same content in Brazilian Portuguese; code
  stays in English) and `CHANGELOG.md` in the same commit. New README code must run.
- A new widget, effect or pattern, or a renamed one, also updates `skills/tuitela/` (its code and names are tested in
  `tests/docs/test_skill.py`).
