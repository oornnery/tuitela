"""Autocomplete: a field with suggestions in a floating dropdown, by prefix or fuzzy search, or with rows the page
works out itself (commands that start with `/`), shown as a command line does: the names in columns and the
description of the marked one in a box."""

from __future__ import annotations

from .... import Autocomplete, AutocompleteState, Col, Field, FormField, Model, Text, Update, fuzzy_filter
from ...page import Page

HEADERS = (
    ("Accept", "media types the client accepts"), ("Accept-Charset", "accepted character sets"),
    ("Accept-Encoding", "accepted compressions"), ("Accept-Language", "preferred languages"),
    ("Authorization", "request credentials"), ("Cache-Control", "cache rules"),
    ("Content-Type", "type of the sent body"), ("Cookie", "stored cookies"), ("Origin", "request origin"),
    ("User-Agent", "who is making the request"), ("X-Request-ID", "request identifier"),
)
LANGS = ("Python", "Rust", "Go", "Haskell", "Elixir", "TypeScript", "JavaScript", "Lua", "Zig", "OCaml", "Ruby",
         "Kotlin", "Swift", "Clojure", "Erlang")
COMMANDS = (("/clear", "empty the list"), ("/help", "show the keys"), ("/quit", "leave the app"),
            ("/tasks", "list the tasks"), ("/theme", "pick a theme"))
COMMAND_ROWS = 3  # rows of the command dropdown: the others scroll


class State(Model):
    header: AutocompleteState = AutocompleteState()
    lang: AutocompleteState = AutocompleteState(fuzzy=True)
    picked: str = ""
    draft: Field = Field()  # a plain Field: the page decides the rows and which one is marked
    menu: int = 0
    ran: str = ""

    @property
    def rows(self) -> tuple[tuple[str, str], ...]:
        text = self.draft.value
        return tuple(fuzzy_filter(text, COMMANDS)) if text.startswith("/") else ()  # "/tm" finds /theme

    @property
    def choosing(self) -> bool:
        return bool(self.rows)


def edited(s: State, _text: str) -> State:
    return s.set(menu=0)


def ran(s: State, text: str) -> State:
    return s.set(ran=text, draft=Field(), menu=0)


update = Update()


@update.key("up", "down", help="command", when="choosing")
def move(s: State, key) -> State:
    return s.set(menu=(s.menu + (1 if key.name == "down" else -1)) % len(s.rows))


@update.key("tab", help="complete", when="choosing")
def complete(s: State) -> State:
    return s.set(draft=Field(s.rows[s.menu][0]), menu=0)


def picked(s: State, text: str) -> State:
    return s.set(picked=text)


def view(s: State):
    with Col(gap=1):
        yield FormField("HTTP header (prefix)",
                        Autocomplete(s.header, HEADERS, placeholder="type Acc…", on_pick=picked),
                        hint="↑/↓ choose · tab or enter accept · esc close")
        yield FormField("Language (fuzzy search)",
                        Autocomplete(s.lang, LANGS, placeholder="type pyt, tsc, hkl…", on_pick=picked),
                        hint="fuzzy=True: the letters only need to appear in order")
        yield FormField("Command (rows of your own, columns=True)",
                        Autocomplete(s.draft, suggestions=s.rows, index=s.menu, query=s.draft.value,
                                     placeholder="type /", on_change=edited, on_submit=ran, keeps=("tab",),
                                     max_rows=COMMAND_ROWS, columns=True),
                        hint="a Field and suggestions=: ↑/↓ and tab are the page's keys · enter runs")
        yield Text(f"values: {s.header.value or '—'} · {s.lang.value or '—'} · last picked: {s.picked or '—'}"
                   f" · ran: {s.ran or '—'}", style="$muted")


PAGE = Page("Autocomplete", "Input", "suggestions in a floating dropdown, by prefix or fuzzy search", view, '''
field: AutocompleteState = AutocompleteState()  # fuzzy=True: fuzzy search
Autocomplete(m.field, ITEMS, placeholder="…", on_pick=picked)   # picked(m, text)
# ITEMS: str or (text, description); a click outside closes the dropdown
rows = fuzzy_filter(m.draft.value, COMMANDS)        # letters in order, best first
Autocomplete(m.draft, suggestions=rows, index=m.menu, query=m.draft.value,
             keeps=("tab",), max_rows=3, columns=True,    # a plain Field: your rows,
             on_change=edited, on_submit=run)             # shown as a command line
''', State(), update)
