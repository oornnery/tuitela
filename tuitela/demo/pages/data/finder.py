"""Finder: fuzzy search over a few thousand fake file paths, with matched letters and a preview. f2 switches to
the boxed look: the list in a box with the query over a rule, the preview in the box beside it."""

from __future__ import annotations

from .... import Code, Col, Model, Text, Update, fx
from ....widgets.data.finder import Finder, FinderState
from ...page import Page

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
    files: FinderState = FinderState(fake_paths())
    opened: str = ""
    boxed: bool = False

    @property
    def searching(self) -> bool:
        return bool(self.files.query.value)


def opened(s: State, path: str):
    return s.set(opened=path), fx.toast(path, "success", "Opened")


def view(s: State):
    with Col(gap=1):
        yield Finder(s.files, preview=preview, on_pick=opened, boxed=s.boxed, grow=1)
        if s.opened:
            yield Text(("opened ", "$muted"), (s.opened, "bold $success"))
        else:
            yield Text("type to search · ↑/↓ move · enter or a second click opens · esc clears · f2 boxed",
                       style="$muted")


update = Update()


@update.key("f2", help="boxed")
def toggle_boxed(s: State) -> State:
    return s.set(boxed=not s.boxed)


@update.key("esc", help="clear", when="searching")
def clear(s: State) -> State:
    """esc clears the search; with nothing typed it is left to the gallery (back to the menu)."""
    return s.set(files=s.files.search(""))


PAGE = Page("Finder", "Data", "Fuzzy finder with ranked matches and a preview", view, '''
files: FinderState = FinderState(paths)     # str or (text, value) items
Finder(m.files, preview=show, on_pick=open_file)   # open_file(m, value)
Finder(m.files, preview=show, boxed=True)   # the list in a box, the preview beside
# typing, arrows, clicks and the wheel need no code  (or: fx.find(paths, on_pick=...))
''', State(), update)
