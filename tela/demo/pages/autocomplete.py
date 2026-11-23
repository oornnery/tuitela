"""Autocomplete: a field with suggestions in a floating dropdown (by prefix or fuzzy search)."""

from __future__ import annotations

from ... import Autocomplete, Click, FormField, Key, Model, Suggest, Text, Update, col
from ..page import Ctx, Page

HEADERS = (
    ("Accept", "media types the client accepts"), ("Accept-Charset", "accepted character sets"),
    ("Accept-Encoding", "accepted compressions"), ("Accept-Language", "preferred languages"),
    ("Authorization", "request credentials"), ("Cache-Control", "cache rules"),
    ("Content-Type", "type of the sent body"), ("Cookie", "stored cookies"), ("Origin", "request origin"),
    ("User-Agent", "who is making the request"), ("X-Request-ID", "request identifier"),
)
LANGS = ("Python", "Rust", "Go", "Haskell", "Elixir", "TypeScript", "JavaScript", "Lua", "Zig", "OCaml", "Ruby",
         "Kotlin", "Swift", "Clojure", "Erlang")
ITEMS = (HEADERS, LANGS)


class State(Model):
    fields: tuple[Suggest, ...] = (Suggest(), Suggest(fuzzy=True))
    sel: int = 0


def view(s: State, ctx: Ctx):
    def on(i: int) -> bool:
        return ctx.focused and s.sel == i

    return col(
        FormField("HTTP header (prefix)", Autocomplete(s.fields[0], HEADERS, placeholder="type Acc…",
                                                     focused=on(0), id="ac0"),
                  hint="↑/↓ choose · tab or enter accept · esc close", focused=on(0), id=("ac", 0)),
        FormField("Language (fuzzy search)", Autocomplete(s.fields[1], LANGS, placeholder="type pyt, tsc, hkl…",
                                                          focused=on(1), id="ac1"),
                  hint="fuzzy=True: the letters only need to appear in order", focused=on(1), id=("ac", 1)),
        Text("The dropdown floats over what comes below and opens upward when it does not fit.", style="$muted"),
        Text(f"values: {s.fields[0].value or '—'} · {s.fields[1].value or '—'}", style="$muted"),
        gap=1,
    )


update = Update()


@update.on(Key)
def keys(s: State, key: Key):
    field, items = s.fields[s.sel], ITEMS[s.sel]
    if field.showing(items) or key.name not in ("tab", "shift+tab", "down", "up"):
        if not field.handles(key, items):
            return None
        fields = list(s.fields)
        fields[s.sel] = field.handle(key, items)
        return s.set(fields=tuple(fields))
    return s.set(sel=(s.sel + 1) % len(ITEMS))  # no open dropdown: tab/↑/↓ switch fields


@update.on(Click, target=("ac", int))
def focus_field(s: State, msg: Click) -> State:
    return s.set(sel=msg.target[1])


@update.on(Click, target=(lambda t: t in ("ac0", "ac1"), int))
def pick(s: State, msg: Click) -> State:
    i = int(msg.target[0][-1])
    fields = list(s.fields)
    fields[i] = fields[i].pick(ITEMS[i], msg.target[1])
    return s.set(fields=tuple(fields), sel=i)


PAGE = Page("Autocomplete", "Input", "suggestions in a floating dropdown, by prefix or fuzzy search", view, '''
field: Suggest = Suggest()                        # in the model (fuzzy=True for fuzzy search)
m.set(field=m.field.handle(key, ITEMS))           # in update
Autocomplete(m.field, ITEMS, placeholder="…")     # ITEMS: strings or (text, description) pairs
''', State(), update, typing=lambda s: True)
