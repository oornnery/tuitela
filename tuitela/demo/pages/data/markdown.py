"""Markdown with colored code, inside a scrolling Viewport; and Bullets, a list of plain text with bullets,
numbers, letters or roman numerals, nested by level."""

from __future__ import annotations

from .... import Col, Markdown, Panel, Row, Viewport
from ....render.options import BulletMarker
from ....widgets.data.bullets import Bullets
from ...page import Page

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


STEPS = ("install", "configure", ("the theme", ("colors", "borders"), "the keys"), "run")
NESTED = ("plan", "build", ("tests", "docs"), "ship")
SHORT = ("plan", "build", "ship")
MARKERS: tuple[BulletMarker, ...] = ("a.", "i.")  # side by side, below the numbered list
BULLETS_WIDTH = 30  # the column of Bullets beside the document


def view(s: None):
    with Row(gap=1, grow=1):
        with Panel(title="Markdown inside a Viewport", grow=1):
            yield Viewport(Markdown(DOC, copy=True), focusable=True)
        with Col(width=BULLETS_WIDTH):
            with Panel(title="Bullets(items)"):
                yield Bullets(STEPS)
            with Panel(title='marker="1."'):
                yield Bullets(NESTED, marker="1.")
            with Row(gap=1):
                for marker in MARKERS:
                    with Panel(title=f'"{marker}"', grow=1):
                        yield Bullets(SHORT, marker=marker)


PAGE = Page("Markdown", "Data", "Markdown with colored code, inside a Viewport; Bullets", view, '''
Viewport(Markdown(text))    # scrolls by itself: wheel, pgup/pgdn, home/end
Markdown("see the [docs](https://example.com)")           # clickable link (OSC 8)
Markdown(text, copy=True)                       # a copy button on every code block
Bullets(("install", ("theme", "keys"), "run"), marker="1.")   # or "•", "a.", "i."
''')
