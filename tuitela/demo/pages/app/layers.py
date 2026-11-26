"""Layers: nodes drawn one over the other. A card placed with Align (a margin from the edges, a backdrop that darkens
the page), a Modal with no shadow, a key menu (Help in rows inside a titled Panel), the Toasts stack drawn by hand
in a corner and the ThemePicker as a layer of the page."""

from __future__ import annotations

from .... import (
    THEMES,
    Align,
    Button,
    Col,
    Help,
    Key,
    Layers,
    Modal,
    Model,
    Panel,
    Row,
    Text,
    ThemePicker,
    Toast,
    Toasts,
    Update,
    fx,
    look,
)
from ...page import Page

NAMES = tuple(THEMES)
NOTES = (Toast("3 files written", "success", "Saved", subtitle="ctrl+z undoes"),
         Toast("the disk is almost full", "warning", "Careful"))
TOAST_WIDTH = 34
MARGIN = (1, 2)  # rows and columns between a layer and the edges
CARD_WIDTH = 46
WINDOW_WIDTH = 44
OPEN = {"c": "card", "w": "window", "k": "keys", "t": "themes"}  # key: the layer it opens
SPACE = (("f", "Open file picker"), ("w", "Write changes to disk"), ("b", "Open buffer picker"),
         ("/", "Global search"), ("?", "Open command palette"), ("q", "Close the current view"))


class State(Model):
    over: str = ""  # the layer open over the page: "", "card", "window", "keys" or "themes"
    theme: int = 0  # the marked row of the theme picker

    @property
    def opened(self) -> bool:
        return bool(self.over)

    @property
    def picking(self) -> bool:
        return self.over == "themes"


CLOSERS = {"card": "close-card", "keys": "close-keys", "window": "close"}  # the button that takes the focus


def show(s: State, layer: str):
    opened = s.set(over=layer, theme=NAMES.index(look.theme.name))
    return (opened, fx.focus(CLOSERS[layer])) if layer in CLOSERS else opened


def close(s: State):
    return s.set(over=""), fx.focus(s.over)  # back to the button that opened the layer


update = Update()


@update.key("c", "w", "k", "t", help="open a layer", unless="opened")
def by_key(s: State, key: Key):
    return show(s, OPEN[key.name])


update.key("esc", help="close", when="opened")(close)


@update.key("up", "down", help="theme", when="picking")
def mark(s: State, key: Key) -> State:
    return s.set(theme=(s.theme + (1 if key.name == "down" else -1)) % len(NAMES))


@update.key("enter", help="apply", when="picking")
def apply(s: State) -> State:
    look.set(theme=NAMES[s.theme])  # a global of the library: every frame after this uses it
    return close(s)


def page(s: State):
    press = None if s.opened else show  # under an open layer the buttons are only drawn: its keys are the layer's
    with Col(gap=1):
        yield Text("Layers(page, toasts, card): each node is drawn over the ones before it.")
        with Row(gap=2):
            for key, layer in OPEN.items():
                yield Button(f"{layer} ({key})", on_click=press, value=layer, key=layer)
        yield Text("card: Align with margin= and backdrop=True · window: Modal(shadow=False) · keys: Help(rows=True) "
                   "in a Panel · themes: ThemePicker", style="$muted")
        yield Text("the two boxes at the bottom right are Toasts(items), placed with Align", style="$muted")


def card() -> Panel:
    call = Text('Align(card, "right", "top", margin=(1, 2), backdrop=True)')
    # a button keeps the focus inside the page while the buttons under the layer are only drawn, so esc reaches it
    closer = Row(Button("Close (esc)", on_click=close, key="close-card"))
    return Panel(call, closer, title="card", style="on $surface", width=CARD_WIDTH)


def window():
    with Modal(title="Modal", width=WINDOW_WIDTH, shadow=False):
        yield Text("shadow=False: a window with no shadow")
        yield Text("")
        yield Row(Button("Close", variant="primary", on_click=close, key="close"))


def view(s: State):
    with Layers(grow=1):
        yield page(s)
        yield Align(Toasts(NOTES, width=TOAST_WIDTH, bar=True), "right", "bottom", margin=MARGIN)
        if s.over == "card":
            yield Align(card(), "right", "top", margin=MARGIN, backdrop=True)
        if s.over == "window":
            yield from window()
        if s.over == "keys":
            closer = Row(Button("Close (esc)", on_click=close, key="close-keys"))
            yield Align(Panel(Help(SPACE, rows=True), closer, title="Space", style="on $surface"), "left", "bottom",
                        margin=MARGIN)
        if s.picking:
            yield ThemePicker(s.theme, active=look.theme.name, title="ThemePicker")


PAGE = Page("Layers", "App", "Align with a margin and a backdrop, a Modal with no shadow, Toasts and ThemePicker as "
            "layers", view, '''
Layers(page, Align(Toasts(items, bar=True), "right", "bottom", margin=(1, 2)))
Align(card, "right", "top", margin=(1, 2), backdrop=True)     # darkens what is under
Modal(Text("saved"), title="Done", width=44, shadow=False)    # a window in the middle
ThemePicker(m.row, active=look.theme.name)     # what fx.pick_theme() opens
Align(Panel(Help(pairs, rows=True), title="Space"), "left", "bottom")    # a key menu
Toast("3 files written", "success", "Saved", subtitle="ctrl+z undoes")
''', State(), update)
