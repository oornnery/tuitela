"""Markdown com código colorido, dentro de um Viewport com rolagem."""

from __future__ import annotations

from ... import Key, Markdown, Model, Panel, Scroll, Update, Viewport, clamp
from ..page import Ctx, Page

MAX_SCROLL = 60
DOC = """# Markdown

Suporta **negrito**, *itálico*, `código`, ~~riscado~~ e [links](https://example.com).

- itens com marcador
- e numerados:

1. primeiro
2. segundo

> Citações ficam com uma barra ao lado.

```python
def ola(nome: str) -> str:
    return f"olá, {nome}"  # blocos com linguagem ganham cores
```

```rust
fn main() {
    let total: i32 = (1..=10).sum();
    println!("{}", total);
}
```

---

Role com ↑/↓, pgup/pgdn ou a roda do mouse.
""" + "\n".join(f"- linha {i} para testar a rolagem" for i in range(1, 25))


class State(Model):
    scroll: int = 0


def view(s: State, ctx: Ctx):
    return Panel(Viewport(Markdown(DOC), s.scroll), title="Markdown dentro de um Viewport", focused=ctx.focused,
                 grow=1)


update = Update()


@update.key("up", "k", "down", "j", "pgup", "pgdn", help="rola")
def scroll(s: State, key: Key) -> State:
    step = {"up": -1, "k": -1, "down": 1, "j": 1, "pgup": -10, "pgdn": 10}[key.name]
    return s.set(scroll=clamp(s.scroll + step, 0, MAX_SCROLL))


@update.on(Scroll)
def wheel(s: State, msg: Scroll) -> State:
    return s.set(scroll=clamp(s.scroll + msg.delta * 3, 0, MAX_SCROLL))


PAGE = Page("Markdown", "Dados", "Markdown com código colorido, dentro de um Viewport", view, '''
Viewport(Markdown(texto), offset=m.rolagem)     # offset maior que o possível é ajustado
Markdown("veja a [documentação](https://example.com)")    # link clicável (OSC 8)
''', State(), update)
