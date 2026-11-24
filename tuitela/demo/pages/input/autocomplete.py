"""Autocomplete: a field with suggestions in a floating dropdown (by prefix or fuzzy search)."""

from __future__ import annotations

from .... import Autocomplete, FormField, Model, Suggest, Text, col
from ...page import Ctx, Page

HEADERS = (
    ("Accept", "media types the client accepts"), ("Accept-Charset", "accepted character sets"),
    ("Accept-Encoding", "accepted compressions"), ("Accept-Language", "preferred languages"),
    ("Authorization", "request credentials"), ("Cache-Control", "cache rules"),
    ("Content-Type", "type of the sent body"), ("Cookie", "stored cookies"), ("Origin", "request origin"),
    ("User-Agent", "who is making the request"), ("X-Request-ID", "request identifier"),
)
LANGS = ("Python", "Rust", "Go", "Haskell", "Elixir", "TypeScript", "JavaScript", "Lua", "Zig", "OCaml", "Ruby",
         "Kotlin", "Swift", "Clojure", "Erlang")


class State(Model):
    header: Suggest = Suggest()
    lang: Suggest = Suggest(fuzzy=True)
    picked: str = ""


def picked(s: State, text: str) -> State:
    return s.set(picked=text)


def view(s: State, ctx: Ctx):
    return col(
        FormField("HTTP header (prefix)", Autocomplete(s.header, HEADERS, placeholder="type Acc…", on_pick=picked),
                  hint="↑/↓ choose · tab or enter accept · esc close"),
        FormField("Language (fuzzy search)", Autocomplete(s.lang, LANGS, placeholder="type pyt, tsc, hkl…",
                                                          on_pick=picked),
                  hint="fuzzy=True: the letters only need to appear in order"),
        Text("The dropdown floats over what comes below and opens upward when it does not fit.", style="$muted"),
        Text(f"values: {s.header.value or '—'} · {s.lang.value or '—'} · last picked: {s.picked or '—'}",
             style="$muted"),
        gap=1,
    )


PAGE = Page("Autocomplete", "Input", "suggestions in a floating dropdown, by prefix or fuzzy search", view, '''
field: Suggest = Suggest()                     # fuzzy=True: fuzzy search
Autocomplete(m.field, ITEMS, placeholder="…", on_pick=picked)   # picked(m, text)
# ITEMS: str or (text, description); a click outside closes the dropdown
''', State())
