"""Autocomplete: a field with suggestions in a floating dropdown (by prefix or fuzzy search)."""

from __future__ import annotations

from .... import Autocomplete, Click, Focus, FormField, Model, Suggest, Text, Update, col
from ....core.update import UNHANDLED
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
ITEMS = {"header": HEADERS, "lang": LANGS}


class State(Model):
    focus: Focus = Focus(tuple(ITEMS))
    header: Suggest = Suggest(id="header")
    lang: Suggest = Suggest(fuzzy=True, id="lang")

    @property
    def field(self) -> Suggest:
        return getattr(self, self.focus.current)

    @property
    def showing(self) -> bool:
        """The focused field has its dropdown open (it keeps tab and the arrows)."""
        return bool(self.field.showing(ITEMS[self.focus.current]))


def view(s: State, ctx: Ctx):
    def on(name: str) -> bool:
        return ctx.focused and s.focus.is_on(name)

    return col(
        FormField("HTTP header (prefix)", Autocomplete(s.header, HEADERS, placeholder="type Acc…",
                                                     focused=on("header")),
                  hint="↑/↓ choose · tab or enter accept · esc close", focused=on("header"), id="header"),
        FormField("Language (fuzzy search)", Autocomplete(s.lang, LANGS, placeholder="type pyt, tsc, hkl…",
                                                          focused=on("lang")),
                  hint="fuzzy=True: the letters only need to appear in order", focused=on("lang"), id="lang"),
        Text("The dropdown floats over what comes below and opens upward when it does not fit.", style="$muted"),
        Text(f"values: {s.header.value or '—'} · {s.lang.value or '—'}", style="$muted"),
        gap=1,
    )


update = Update()


@update.on(Click, when=lambda s: s.showing)
def click_outside(s: State, msg: Click):
    """A click closes the open dropdown (or picks its row) and, if it was elsewhere, still reaches its target."""
    name = s.focus.current
    closed = s.set(**{name: s.field.handle(msg, ITEMS[name])})
    if isinstance(msg.target, tuple) and msg.target[0] == name:  # a row of the dropdown: picked
        return closed
    result = update.dispatch(closed, msg)
    return closed if result is UNHANDLED else result


def no_dropdown(s: State) -> bool:
    return not s.showing


update.focus("focus", next=("tab", "down"), prev=("shift+tab", "up"), help="next field", when=no_dropdown)
update.bind("header", when=lambda s: s.focus.is_on("header"), args=lambda s: (HEADERS,))
update.bind("lang", when=lambda s: s.focus.is_on("lang"), args=lambda s: (LANGS,))


PAGE = Page("Autocomplete", "Input", "suggestions in a floating dropdown, by prefix or fuzzy search", view, '''
field: Suggest = Suggest(id="field")            # fuzzy=True: fuzzy search
update.bind("field", args=lambda m: (ITEMS,))  # keys, clicks; a click outside closes
Autocomplete(m.field, ITEMS, placeholder="…")  # ITEMS: str or (text, description)
''', State(), update, typing=lambda s: True)
