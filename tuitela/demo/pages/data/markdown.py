"""Markdown with colored code, inside a scrolling Viewport."""

from __future__ import annotations

from .... import Markdown, Panel, Viewport
from ...page import Ctx, Page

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

Scroll with pgup/pgdn, home/end or the mouse wheel.
""" + "\n".join(f"- line {i} to test scrolling" for i in range(1, 25))


def view(s: None, ctx: Ctx):
    return Panel(Viewport(Markdown(DOC, copy=True), focusable=True), title="Markdown inside a Viewport", grow=1)


PAGE = Page("Markdown", "Data", "Markdown with colored code, inside a Viewport", view, '''
Viewport(Markdown(text))    # scrolls by itself: wheel, pgup/pgdn, home/end
Markdown("see the [docs](https://example.com)")           # clickable link (OSC 8)
Markdown(text, copy=True)                       # a copy button on every code block
''')
