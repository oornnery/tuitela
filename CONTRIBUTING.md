# Contributing to tuitela

tuitela is pure Python (3.10+) and has no runtime dependencies. The development tools live in the `dev` group of
`pyproject.toml` and run with [uv](https://docs.astral.sh/uv/).

## Set up the environment

```bash
uv sync --group dev                 # pytest and pytest-cov
uv sync --group dev --group chat    # also the chat example dependencies (Python 3.11+)
```

## Everyday commands

```bash
uv run --group dev pytest -q                                  # tests (the chat one is skipped without the chat group)
uv run --group dev --group chat pytest -q                     # all tests, including the chat
uvx ruff check                                                # lint (rules in [tool.ruff])
uvx ruff format --diff                                        # shows what the formatter would change
uvx ty check                                                  # type checking (settings in [tool.ty])
uv run --group dev pytest -q --cov --cov-report=term-missing  # coverage of tuitela/ (without tuitela/demo)
uv run python bench.py                                        # cost per frame: table and form
uv run python bench.py --json                                 # the same bench as JSON, to compare
```

Screen snapshots live in `tests/snapshots/`. To rewrite them after an intended visual change:

```bash
TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q
```

CI (`.github/workflows/ci.yml`) runs the lint, the tests on Linux (3.10, 3.12 and 3.13), on Windows and on macOS
(3.12) and the chat tests in a separate job (3.12).

## Conventions

- **Widgets are classes.** `Text`, `Panel`, `Input`... To compose your own, subclass `Component` and write
  `build()`. Lowercase functions (`row`, `col`, `center`) are only layout shortcuts.
- **Lowercase function names** (`snake_case`); classes in `PascalCase`; constants in `UPPER_CASE`.
- **Imports at the top of the module**, never inside a function. Platform-specific imports go under the
  `if os.name == "nt":` guard (see `tuitela/core/terminal.py`).
- **`__all__` only in `tuitela/__init__.py`**: it is the public API. The other modules do not declare `__all__`.
- **Immutable models**: state subclasses `Model` (a frozen dataclass) and changes with `.set()`, which returns a
  copy. Never change lists or attributes in place; use tuples and the helpers in `tuitela.core.state`.
- **Functions under 50 lines.** Past that, split into smaller functions with names that say what they do.
- **Named constants** for limits, times and sizes, instead of bare numbers in the middle of the code.
- **Docstrings, comments and interface text in English.**
- **No runtime dependencies.** Development tools go into the `[dependency-groups]` groups.
- **No legacy or compatibility code.** When an API is replaced, the old one goes away in the same commit, along
  with its uses.
- **Lines up to 120 columns.** `ruff check` flags anything longer.
- **Conventional commits**: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `ci:`,
  `perf:`.

Every new feature comes with a test. For whole apps, use `tuitela.testing` (`press`, `Tester`, `assert_snapshot`):
the tests run without a terminal.

## How the demo is organized

The demo (`uv run tuitela`) is a gallery: every feature has a live example with its code next to it.

```
tuitela/demo/
  app.py        the shell: sidebar, search, palette and message routing to the open page
  page.py       the page contract: Page, Ctx and the menu groups
  pages/        one page per file
    __init__.py the menu order (PAGES)
```

Each file in `tuitela/demo/pages/` exports a `PAGE` with a name, group, description, initial state, its own `Update`,
view and the sample code. To add a page:

1. Create `tuitela/demo/pages/<name>.py` by copying a similar page (for example `form.py`).
2. Import the module in `tuitela/demo/pages/__init__.py` and put its `PAGE` in the right group of `PAGES`.
3. Run `uv run tuitela` to check the page, and `uv run --group dev pytest -q` for the demo tests.
