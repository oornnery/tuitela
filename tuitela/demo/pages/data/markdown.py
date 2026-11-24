"""Markdown with colored code, inside a scrolling Viewport."""

from __future__ import annotations

from .... import Key, Markdown, Model, Panel, Scroll, Update, Viewport, clamp
from ...page import Ctx, Page

MAX_SCROLL = 60
DOC = """# Markdown

Supports **bold**, *italic*, `code`, ~~strikethrough~~ and [links](https://example.com).

- bullet items
- and numbered ones:

1. first
2. second

> Quotes get a bar on the side.

```python
def hello(name: str) -> str:
    return f"hello, {name}"  # blocks with a language get colors
```

```rust
fn main() {
    let total: i32 = (1..=10).sum();
    println!("{}", total);
}
```

---

Scroll with ↑/↓, pgup/pgdn or the mouse wheel.
""" + "\n".join(f"- line {i} to test scrolling" for i in range(1, 25))


class State(Model):
    scroll: int = 0


def view(s: State, ctx: Ctx):
    return Panel(Viewport(Markdown(DOC, copy=True), s.scroll), title="Markdown inside a Viewport", focused=ctx.focused,
                 grow=1)


update = Update()


@update.key("up", "k", "down", "j", "pgup", "pgdn", help="scroll")
def scroll(s: State, key: Key) -> State:
    step = {"up": -1, "k": -1, "down": 1, "j": 1, "pgup": -10, "pgdn": 10}[key.name]
    return s.set(scroll=clamp(s.scroll + step, 0, MAX_SCROLL))


@update.on(Scroll)
def wheel(s: State, msg: Scroll) -> State:
    return s.set(scroll=clamp(s.scroll + msg.delta * 3, 0, MAX_SCROLL))


PAGE = Page("Markdown", "Data", "Markdown with colored code, inside a Viewport", view, '''
Viewport(Markdown(text), offset=m.scroll)       # an offset past the end is clamped
Markdown("see the [docs](https://example.com)")           # clickable link (OSC 8)
Markdown(text, copy=True)                       # a copy button on every code block
''', State(), update)
