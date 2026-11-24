"""Finder: fuzzy search over a few thousand fake file paths, with matched letters and a preview."""

from __future__ import annotations

from .... import Click, Code, Key, Model, Text, Update, col, toast
from ....widgets.finder import Finder, FinderState
from ...page import Ctx, Page

FOLDERS = ("src", "tests", "docs", "tuitela/core", "tuitela/render", "tuitela/widgets", "examples", "scripts")
NAMES = ("app", "finder", "theme", "buffer", "layout", "keys", "worker", "markdown", "table", "canvas")
EXTENSIONS = (".py", ".md", ".toml", ".json")
VARIANTS = 6  # copies of each name per folder (finder_2.py...)
LANGUAGES = {"py": "python", "json": "json", "toml": "toml"}


def fake_paths() -> tuple[str, ...]:
    return tuple(f"{folder}/{name}{f'_{n}' if n else ''}{ext}" for folder in FOLDERS for name in NAMES
                 for n in range(VARIANTS) for ext in EXTENSIONS)


def preview(path: str):
    """A made-up file body: the demo has no real files to read."""
    name = path.rsplit("/", 1)[-1]
    stem, ext = name.rsplit(".", 1)
    if ext == "md":
        return Text(f"# {stem}\n\nNotes about {path}.")
    body = f'"""{path}"""\n\n\ndef {stem}():\n    return "{name}"\n' if ext == "py" else f"# {path}\nname = '{stem}'\n"
    return Code(body, LANGUAGES.get(ext))


class State(Model):
    files: FinderState = FinderState(fake_paths(), id="finder")
    opened: str = ""


def view(s: State, ctx: Ctx):
    status = Text(("opened ", "$muted"), (s.opened, "bold $success")) if s.opened else \
        Text("type to search · ↑/↓ move · enter or a second click opens · esc clears", style="$muted")
    return col(Finder(s.files, preview=preview, focused=ctx.focused, grow=1), status, gap=1)


update = Update()


@update.on((Key, Click))
def chose(s: State, msg):
    path = s.files.picked(msg)
    return (s.set(opened=path), toast(path, "success", "Opened")) if path is not None else None


@update.key("esc", help="clear", when=lambda s: bool(s.files.query.value))
def clear(s: State) -> State:
    """esc clears the search; with nothing typed it is left to the gallery (back to the menu)."""
    return s.set(files=s.files.search(""))


update.bind("files")


PAGE = Page("Finder", "Data", "Fuzzy finder with ranked matches and a preview", view, '''
files: FinderState = FinderState(paths, id="files")   # str or (text, value) items
update.bind("files")                                  # typing, arrows, clicks, wheel
path = m.files.picked(msg)                            # enter, or click the marked row
Finder(m.files, preview=lambda p: Code(read(p)))      # or: find(paths, tag="open")
''', State(), update, typing=lambda s: True)
