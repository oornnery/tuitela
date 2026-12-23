# tuitela

![tuitela](docs/images/banner.gif)

[![lint](https://github.com/oornnery/tuitela/actions/workflows/lint.yml/badge.svg)](https://github.com/oornnery/tuitela/actions/workflows/lint.yml)
[![test](https://github.com/oornnery/tuitela/actions/workflows/test.yml/badge.svg)](https://github.com/oornnery/tuitela/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/tuitela.svg)](https://pypi.org/project/tuitela/)
[![Python](https://img.shields.io/pypi/pyversions/tuitela.svg)](https://pypi.org/project/tuitela/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English](README.md) · Português (Brasil)

Interfaces de terminal em Python puro. Seu app é um modelo imutável, um `update` que transforma mensagens no
próximo modelo e uma `view` que desenha o modelo como uma árvore de widgets. Python 3.10+, sem dependências,
Linux, macOS e Windows 10+.

![O demo: passando pelas páginas e abrindo um diálogo](docs/images/demo.gif)

## A ideia

- **O estado é um valor só.** Um `Model` é uma dataclass congelada. `.set(...)` devolve uma cópia alterada; nada
  muda no lugar, então cada frame sai de um valor que você pode imprimir, comparar e testar.
- **`update` e `view` são funções comuns.** Uma tecla, um clique, um timer ou um job que terminou vira uma
  mensagem; o `update` devolve o próximo modelo (e talvez um efeito, como abrir um diálogo); a `view` desenha.
- **Os widgets se ligam sozinhos.** `Input(m.draft)` recebe o estado direto do modelo. O App descobre onde esse
  estado mora, entrega as teclas para ele e grava o novo estado de volta. Não existe código de ligação.
- **Um jeito de fazer cada coisa.** Callback é função com nome. Ação por item usa `value=`. Condição é o nome de
  um campo ou propriedade. Diálogo é um efeito que chama você de volta.

Ele é bom no que um app de terminal precisa no dia a dia: formulários, listas e tabelas que continuam rápidas com
100.000 linhas, diálogos que se empilham, jobs em segundo plano que informam o progresso, mouse e temas prontos,
e um driver de testes que roda o app inteiro sem terminal. Só as células que mudaram chegam ao terminal.

## Instalação

```bash
pip install tuitela
# ou
uv add tuitela
```

Teste o demo sem instalar nada (Linux, macOS e Windows):

```bash
uvx tuitela
```

A partir do código-fonte:

```bash
git clone https://github.com/oornnery/tuitela
cd tuitela
uv sync              # ou: pip install .
uv run tuitela       # o demo
```

Se um agente de IA escreve o seu app, dê a ele a [skill da tuitela](skills/tuitela/SKILL.md): qual widget, layout ou
efeito usar em cada caso, os padrões que a biblioteca espera e os erros a evitar.

```bash
npx skills add oornnery/tuitela
```

## Um primeiro app

`examples/counter.py`:

```python
"""Counter: the smallest tuitela app. + and - (or the buttons) change the value; ctrl+t themes; q quits."""

from tuitela import App, Button, Center, Col, Footer, Model, Panel, Row, markup


class Counter(Model):
    count: int = 0


def inc(m: Counter) -> Counter:
    """add"""
    return m.set(count=m.count + 1)


def dec(m: Counter) -> Counter:
    """subtract"""
    return m.set(count=m.count - 1)


def view(m: Counter):
    color = "$success" if m.count >= 0 else "$error"
    with Center(grow=1), Panel(title="Counter", padding=(1, 3)), Col(gap=1):
        yield markup(f"value: [bold {color}]{m.count}[/]")
        with Row(gap=2):
            yield Button("−", on_click=dec)
            yield Button("+", on_click=inc, variant="primary")
    yield Footer()


if __name__ == "__main__":
    final = App(Counter(), {"+": inc, "-": dec}, view).run()
    print(f"ended at {final.count}")
```

![O contador](docs/images/counter.svg)

A view produz os nós de cima para baixo com `yield`, e `with` põe o que é produzido no bloco dentro de um contêiner
(aqui uma coluna, num painel, no centro). `+` e `-` chamam `inc` e `dec`. Tab passa de um botão para o outro; enter,
espaço ou um clique aperta o botão. `Footer()` lista as teclas, e cada rótulo é a primeira linha da docstring da
função. `q` sai, `ctrl+t` abre o seletor de temas e `run()` devolve o modelo final.

## Como funciona

### O ciclo

Tudo o que acontece vira mensagem. O `update` recebe a mensagem e o modelo atual e devolve o próximo modelo. A
`view` desenha esse modelo; o App compara o frame novo com o anterior e escreve só as células que mudaram.

```mermaid
flowchart LR
    events["tecla, clique, colar, resize,<br/>timer, resultado de job"] -->|mensagem| update
    update -->|próximo modelo| model[("modelo")]
    update -.->|"efeito: diálogo, job, toast, foco"| app["App"]
    app -.->|"callback com a resposta"| update
    model --> view
    view -->|árvore de widgets| diff["render + diff"]
    diff -->|células alteradas| terminal
```

### Para onde vai uma tecla

A tecla vai para o primeiro lugar que a aceita.

```mermaid
flowchart TD
    key["tecla"] --> appkeys{"tecla do App?<br/>(ctrl+t)"}
    appkeys -->|sim| picker["seletor de temas"]
    appkeys -->|não| screen["a tela do topo<br/>(um diálogo é uma tela)"]
    screen --> widget{"o widget focado<br/>aceita?"}
    widget -->|sim| callback["o estado do widget muda,<br/>o callback dele roda"]
    widget -->|não| tab{"tab ou shift+tab?"}
    tab -->|sim| focus["o foco anda"]
    tab -->|não| update{"update: algum<br/>@update.key ou handler ativo?"}
    update -->|sim| handler["sua função"]
    update -->|não| quit["q ou ctrl+c saem;<br/>esc fecha um diálogo"]
```

Um dropdown aberto fica com todas as teclas até fechar. O texto colado vai para o widget focado; a roda do mouse
vai para o widget que está sob o ponteiro.

### Os módulos

Seu código importa nomes de `tuitela`. Cada nome carrega o próprio módulo no primeiro uso, então
`import tuitela` sai barato.

```mermaid
flowchart TB
    app["seu app: from tuitela import ..."] --> api["tuitela (a API pública)"]
    api --> core["core<br/>App, Model, Update, efeitos,<br/>workers, teclas, roteamento do foco, pilot"]
    api --> render["render<br/>Node, Text, Style, temas,<br/>buffer e diff, markup, animação, SVG"]
    api --> layout["layout<br/>Row, Col, Grid, Dock, Fit, Box, Panel,<br/>Viewport, SplitPane, Modal, Scope"]
    api --> widgets["widgets<br/>input, data, feedback, frame,<br/>dialogs, effects, editor, terminal"]
    api --> graphics["graphics<br/>Canvas, Plot, Image, QRCode,<br/>diagramas, editor de nós"]
```

## Conceitos

Os trechos abaixo rodam em sequência: um trecho pode usar o que um anterior definiu.

### O modelo e o `.set`

```python
from tuitela import Field, ListState, Model


class Task(Model):
    title: str
    done: bool = False


class Tasks(Model):
    tasks: ListState = ListState((Task("learn tuitela"), Task("write an app", done=True)))
    draft: Field = Field()

    @property
    def done(self) -> int:
        return sum(t.done for t in self.tasks.items)


before = Tasks()
after = before.set(draft=Field("buy milk"))
assert before.draft.value == "" and after.draft.value == "buy milk"  # `before` did not change
assert after.done == 1
```

Use tuplas, nunca listas. Os estados dos widgets (`Field`, `ListState`, `TableState`, `SelectState`...) também
são modelos. `set_at`, `insert_at`, `remove_at`, `move` e `clamp` ajudam com tuplas.

### `update`, teclas e handlers

Um App recebe um modelo, um update e uma view. O update pode ser um `Update`, um dict de atalhos, ou nada quando
os callbacks dos widgets fazem todo o trabalho:

```python
from tuitela import App, Col, Footer, Input, Model, Panel, Resize, Text, Update, fx


class Note(Model):
    text: Field = Field()
    saved: str = ""
    width: int = 0

    @property
    def dirty(self) -> bool:
        return self.text.value != self.saved


notes = Update()


@notes.key("ctrl+s", help="save", when="dirty")
def save(m: Note):
    return m.set(saved=m.text.value), fx.toast("saved", "success")


@notes.on(Resize)
def resized(m: Note, msg: Resize) -> Note:
    return m.set(width=msg.width)


def note_view(m: Note):
    title = "note *" if m.dirty else "note"
    return Col(Panel(Input(m.text, placeholder="write something"), title=title), Text(f"{m.width} columns"),
               Footer())


App(Note(), notes, note_view).run()
App(Counter(), {"+": inc, "-": dec}, view).run()  # a dict of shortcuts
```

- `@update.key(*keys, help=..., when=..., unless=...)` é um atalho. `help` é o rótulo dele no `Footer()`; teclas
  com o mesmo `help` aparecem numa entrada só (`+/- zoom`). O widget focado pega as teclas dele antes (um campo
  de texto usa ctrl+w para apagar uma palavra); `keep=True` dá a tecla ao atalho:
  `@update.key("ctrl+w", help="close tab", keep=True)`.
- `@update.on(MsgType, attr=pattern, when=..., unless=...)` aceita qualquer mensagem.
  `@update.on(Click, target="reset")` roda quando alguém clica no nó desenhado com `id="reset"`.
- `@update.every(seconds, when=...)` é um timer (veja [Timers](#timers)).
- `update.fallback(fn)` recebe o que ninguém pegou.
- `when=` e `unless=` dão o nome de um campo ou propriedade do modelo. Uma condição complexa vira uma
  `@property` com nome. Um atalho inativo também some do rodapé.

Um handler recebe `(model)` ou `(model, msg)` e devolve o próximo modelo ou `(model, cmd)`. O primeiro handler
que casa ganha; um que devolve `None` passa a mensagem adiante. Um cmd é um efeito, uma função comum (roda numa
thread), uma função async, um gerador async (cada `yield` vira uma mensagem) ou uma lista disso.

### `view` e layout

`view(model)` devolve uma árvore de nós. O layout se resolve com poucos contêineres:

```python
from tuitela import Box, Col, Dock, Fit, Grid, Header, Panel, Row, Span, Text, Viewport


def cards():
    return Grid(Span(Panel("over two columns", title="span"), cols=2), Panel("a"), Panel("b"), Panel("c"),
                Panel("d"), columns="1fr 1fr 16")


def lines():
    return Viewport(Col(*(Text(f"line {i}") for i in range(200))), grow=1)  # scrolls with the wheel


def layout_view(m: Note):
    narrow = Col(cards(), lines(), grow=1)
    wide = Row(Box(cards(), padding=(1, 2), width="40%"), lines(), gap=1, grow=1)
    return Dock(Fit({0: narrow, 100: wide}), top=Header("layout", "a demo"), bottom=Footer())


App(Note(), layout_view).run()
```

- `Row(...)` e `Col(...)` põem os filhos lado a lado ou empilhados; `grow=` divide o espaço livre, `width=` aceita
  células ou porcentagem, `gap=` dá espaço entre eles. Um filho `None` fica de fora: `Col(header if m.header else
  None, body)`.
- `Grid(columns="20 1fr 2fr")` define as colunas por quantidade, largura e fração; `Grid(*cards, min_cell=24)`
  encaixa quantas colunas couberem; `Span(child, cols=2)` ocupa várias células.
- `Dock(body, top=, bottom=, left=, right=)` dá às bordas o tamanho delas e ao corpo o resto.
- `Fit({0: narrow, 80: medium, 120: wide})` desenha o filho certo para a largura disponível.
- As bordas são `"square"` (o padrão; `set_border` troca), `"rounded"`, `"double"`, `"heavy"`, `"dashed"`,
  `"dotted"` e `"ascii"`. `Rule("part", align="center")` desenha uma linha com o título no meio.
- `Row(a, b, c, justify="between")` distribui o espaço que os filhos deixam livre: "start" (o padrão),
  "center", "end", "between", "around" ou "evenly"; `align=` posiciona no outro eixo. `min_height=` e
  `max_height=` limitam a altura como `min_width=` e `max_width=` limitam a largura.
- `Box` põe borda, padding, um título na borda de cima e um subtítulo na de baixo
  (`Panel(rows, title="Files", subtitle="9 of 459")`); `Panel` é uma caixa cuja borda acende quando o foco está
  dentro. `style="on $surface"` preenche a caixa com uma cor.
- `Viewport` rola o filho e acompanha o widget focado (e o passo marcado em um `SequenceView`).
- `SplitPane(menu, page, ratio=0.2, maximum=0.4)` põe um divisor entre dois painéis, arrastado com o mouse ou
  movido com ctrl+←/→; `minimum` e `maximum` dizem até onde ele vai.
- `Center`, `Align`, `Spacer`, `Wrap`, `Layers`, `Collapsible` e `Tooltip` cobrem o resto.

Telas inteiras prontas para copiar (barra lateral, lista e detalhe, bancada, painel de números, chat, quadro, uma
coluna), cada uma com o que um terminal estreito mostra:
[skills/tuitela/references/layouts.md](skills/tuitela/references/layouts.md), e ao vivo na demo, página Layouts.

### Views com `yield`

Uma view (e um `Component.build`) também pode ser um gerador. O que ela dá com `yield` vira uma coluna, `None` fica
de fora, e um contêiner aberto com `with` recebe o que é dado dentro do bloco dele. Estas duas views desenham a
mesma tela:

```python
from tuitela import App, Button, Col, Footer, Header, List, ListState, Model, Panel, Row, Text


class Todos(Model):
    todos: ListState = ListState(("milk", "eggs"))
    note: str = ""


def add(m: Todos) -> Todos:
    return m.set(todos=m.todos.add("bread"), note="added bread")


def clear(m: Todos) -> Todos:
    return m.set(todos=ListState(()), note="")


def call_view(m: Todos):
    return Col(
        Header("todo"),
        Row(Button("Add", on_click=add), Button("Clear", on_click=clear), gap=1),
        Panel(List(m.todos), title="tasks", grow=1),
        Text(m.note, style="$muted") if m.note else None,
        Footer(),
    )


def yield_view(m: Todos):
    yield Header("todo")
    with Row(gap=1):
        yield Button("Add", on_click=add)
        yield Button("Clear", on_click=clear)
    with Panel(title="tasks", grow=1):
        yield List(m.todos)
    if m.note:
        yield Text(m.note, style="$muted")
    yield Footer()


App(Todos(), yield_view).run()
```

- As duas formas desenham a mesma tela. Uma view com `yield` se lê de cima para baixo, e `if` e `for` substituem
  `x if c else None` e listas montadas à mão; os exemplos e a demo são escritos assim. Um nó curto continua sendo
  uma chamada: `yield Row(Text("name"), Input(m.name))`.
- `with` funciona nos contêineres cujos filhos são uma lista simples: `Row`, `Col`, `Wrap`, `Layers`, `Grid`,
  `Box`, `Panel`, `Modal`, `Align`, `Center`, `Viewport`, e `Dock`, em que o bloco é o corpo e as bordas
  continuam como argumentos nomeados (`with Dock(top=Header("app"), bottom=Footer()):`). Vários nós num contêiner
  de um filho só viram uma coluna. Um contêiner recebe os filhos como argumentos ou pelo bloco, não os dois; `with`
  fora de uma view com `yield` é um erro.
- Um `with` abre vários contêineres, cada um dentro do anterior:
  `with Center(grow=1), Panel(title="card"), Col(gap=1):`.
- `yield from part(m)` põe os nós de outro gerador no contêiner aberto, como se estivessem escritos ali;
  `yield part(m)` faz deles uma coluna própria.
- O que a view produz divide a tela como qualquer coluna: o nó que fica com as linhas livres diz isso
  (`with Dock(bottom=Footer(), grow=1):`).
- Onde cabe um nó, um gerador é uma coluna: `Panel(rows(m))`, `lazy(part, item)`, a view de uma tela ou de um
  diálogo, `render_to_string(view(m), 40, 10)`. A coluna cresce quando algo dentro dela cresce.

### Widgets: estado, callbacks e `value=`

Um widget recebe o estado do modelo: `Input(m.draft)`, `List(m.tasks)`, `Select(m.mode)`. Os eventos vão para
callbacks com nome no widget, com o mesmo nome para o mesmo tipo de evento em todo lugar: `on_click` (um botão),
`on_change` (um valor novo), `on_pick` (um item escolhido numa lista, tabela, árvore, menu ou desenho),
`on_submit` (texto enviado), `on_cancel` e `on_close`. Um callback é `(model)` ou `(model, value)`, escolhido
pelo número de parâmetros, e devolve o modelo ou `(model, cmd)`.

```python
from tuitela import Button, Checkbox, Col, Input, Panel, Row, Text, fx


class Signup(Model):
    name: Field = Field()
    agree: bool = False
    saved: tuple[str, ...] = ()


def set_agree(m: Signup, agree: bool) -> Signup:
    return m.set(agree=agree)


def add(m: Signup, name: str):
    if not name.strip():
        return m
    return m.set(saved=(*m.saved, name.strip()), name=Field()), fx.toast("saved", "success")


def remove(m: Signup, i: int) -> Signup:
    return m.set(saved=m.saved[:i] + m.saved[i + 1:])


def saved_row(i: int, name: str):
    return Row(Text(name, grow=1), Button("Remove", on_click=remove, value=i))


def signup_view(m: Signup):
    return Col(
        Panel(Input(m.name, placeholder="your name", on_submit=add), title="name"),
        Checkbox(m.agree, "I accept the terms", on_change=set_agree),
        *(saved_row(i, name) for i, name in enumerate(m.saved)),
        Footer(),
    )


App(Signup(), signup_view).run()
```

- Cada objeto de estado aparece uma vez só no modelo; o App o encontra pela identidade.
- Valores simples (`bool`, `int`, `float`, `str`) não dá para achar pela identidade, então os widgets deles
  recebem o valor e um callback `on_change`: `Checkbox`, `Switch`, `Slider`, `RadioGroup`, `Tabs`, `Paginator`.
- `value=` substitui o valor do evento: `Button("Remove", on_click=remove, value=i)` chama `remove(m, i)`. É
  assim que ações por item funcionam sem lambdas.
- `Clickable(node, on_click=fn, value=i, tip="...")` transforma qualquer nó em alvo de clique.
- `Autocomplete(m.draft, suggestions=rows, index=m.menu, columns=True)` é uma linha de comando: os nomes em
  colunas sobre o campo e a descrição do marcado numa caixa. `ModalEditor(commands=...)` mostra o mesmo sobre o
  prompt `:`, com busca fuzzy, e `info=` põe o texto do próprio app na linha de status.
  `fuzzy_filter(text, rows)` mantém as linhas cujas letras aparecem em ordem, a melhor primeiro: a mesma busca
  para linhas suas.
- `Help(pairs, rows=True)` lista um atalho por linha: num `Panel` com título, é o menu de uma tecla.
  `Finder(m.files, preview=show, boxed=True)` desenha a lista e a prévia cada uma numa caixa, e
  `fx.find(..., boxed=True)` abre assim, sem janela em volta.
- `solid=True` é um segundo visual, blocos de cor no lugar de colchetes e linhas: um `Button` sempre preenchido
  com a cor da variante (o que tem o foco fica mais claro, em negrito e sublinhado), as marcas de um `Checkbox`,
  de um `RadioGroup` e de um `Stepper`, um `Switch` que diz ON ou OFF, um `Slider` preenchido, a aba ativa de
  `Tabs`, e `Header` e `Footer` como barras. `look.set(solid=True)` torna esse o padrão de todo widget que não diz o
  contrário, inclusive dos botões dos diálogos.
- `List`, `Table` e `Tree` também aceitam uma sequência simples; aí o App guarda a linha marcada. Use
  `ListState`, `TableState` ou `TreeState` quando o modelo precisa do índice.

### Foco

O foco mora no App, não no seu modelo. O primeiro widget desenhado começa com ele; tab e shift+tab seguem a
ordem da view; um clique foca o widget sob o ponteiro; `focusable=False` tira um widget da ordem do tab. No
código, `fx.focus("path")` foca o widget cujo estado está nesse caminho de campos, e `fx.focus_back()` devolve o foco
para onde ele estava:

```python
from tuitela import List, fx


class Search(Model):
    items: ListState = ListState(("apple", "banana", "cherry"))
    query: Field = Field()
    searching: bool = False


search = Update()


@search.key("/", help="search", unless="searching")
def start_search(m: Search):
    return m.set(searching=True), fx.focus("query")


def stop_search(m: Search):
    return m.set(searching=False), fx.focus_back()


def search_view(m: Search):
    field = Input(m.query, placeholder="search", on_submit=stop_search, on_cancel=stop_search) if m.searching else None
    shown = tuple(i for i in m.items.items if m.query.value in i)
    return Col(field, List(shown), Footer())


App(Search(), search, search_view).run()
```

Um `Panel` acende a borda quando o widget focado está dentro dele. Se o widget focado some, o foco vai para o
mais próximo.

### Diálogos e efeitos

O efeito é devolvido como cmd. Todo efeito e diálogo fica num namespace só, `fx`: `from tuitela import fx`,
e depois `fx.toast(...)`, `fx.confirm(...)`, `fx.work(...)`. Os diálogos chamam seus callbacks com a resposta.
Cada um é uma tela modal feita de widgets de verdade, então mouse, roda e colar funcionam nele, e os diálogos
se empilham.

```python
from functools import partial

from tuitela import Change, Setting, fx, remove_at


class Doc(Model):
    title: str = "untitled"
    lines: tuple[str, ...] = ("one", "two", "three")
    wrap: bool = False
    words: int = 0


def rename(m: Doc, title: str) -> Doc:
    return m.set(title=title)


def delete_line(m: Doc, *, line: int) -> Doc:
    return m.set(lines=remove_at(m.lines, line))


def changed(m: Doc, change: Change) -> Doc:
    return m.set(**{change.key: change.value})


def counted(m: Doc, words: int) -> Doc:
    return m.set(words=words)


def count_words(text: str) -> int:
    return len(text.split())


def picked(m: Doc, command: str):
    return m, fx.toast(f"picked {command}")


doc = Update()


@doc.key("r", help="rename")
def ask_title(m: Doc):
    return m, fx.prompt("New title?", text=m.title, on_submit=rename)


@doc.key("x", help="delete line")
def ask_delete(m: Doc):
    return m, fx.confirm("Delete the first line?", yes="Delete", danger=True, on_yes=partial(delete_line, line=0))


@doc.key("p", help="commands")
def commands(m: Doc):
    return m, fx.find([("Save", "save", "ctrl+s"), ("Export", "export", "")], title="Commands", on_pick=picked)


@doc.key("s", help="settings")
def options(m: Doc):
    return m, fx.settings([Setting("wrap", "Wrap lines", m.wrap)], on_change=changed)


@doc.key("w", help="count")
def count(m: Doc):
    return m, fx.work(partial(count_words, " ".join(m.lines)), on_done=counted, name="count")


def doc_view(m: Doc):
    return Col(Text(f"{m.title}: {len(m.lines)} lines, {m.words} words"), *(Text(line) for line in m.lines),
               Footer())


App(Doc(), doc, doc_view).run()
```

Quando um callback precisa de mais do que o modelo e a resposta, passe isso com `functools.partial`, como
argumentos nomeados depois do modelo: `on_yes=partial(delete_line, line=0)` chama `delete_line(m, line=0)`. Não
estacione esse contexto no modelo enquanto o diálogo está aberto.

| Efeito | Callbacks |
|---|---|
| `fx.confirm(question, yes=, no=, danger=)` | `on_yes(m)`, `on_no(m)` |
| `fx.prompt(question, text=, placeholder=)` | `on_submit(m, text)`, `on_cancel(m)` |
| `fx.choose(question, options)` | `on_pick(m, option)`, `on_cancel(m)` |
| `fx.alert(*body, title=)` | `on_close(m)` |
| `fx.find(items, preview=)`: itens são `str`, `(text, value)` ou `(text, value, note)`; `ListGroup(label)` põe um cabeçalho sobre eles | `on_pick(m, value)`, `on_cancel(m)` |
| `fx.menu(items, at=(x, y))` | `on_pick(m, label)`, `on_cancel(m)` |
| `fx.pick_file(start, only_dirs=, save=, name=)` | `on_pick(m, path)`, `on_cancel(m)` |
| `fx.pick_date(initial)` | `on_pick(m, date)`, `on_cancel(m)` |
| `fx.pick_color(initial)` | `on_pick(m, "#rrggbb")`, `on_cancel(m)` |
| `fx.pick_theme()` | `on_pick(m, name)`, `on_cancel(m)` |
| `fx.settings([Setting(...)])`: liga/desliga, `options=` ou um número com `minimum=`, `maximum=` | `on_change(m, change)` a cada mudança, `on_close(m)` |
| `fx.work(fn, name=, own_thread=, stop=)` | `on_done(m, result)`, `on_progress(m, value)`, `on_error(m, "Type: message")`, `on_cancel(m)` |
| `fx.run(argv)`: entrega o terminal a um programa (um editor, um pager) | `on_done(m, returncode)` |

Outros efeitos: `fx.toast(message, kind, title, subtitle=)` (uma caixa no canto, com a borda na cor do tipo, o
título na borda de cima e o subtítulo na de baixo), `fx.copy(text)` (área de transferência via OSC 52),
`fx.screenshot(path)` (o frame na tela num arquivo: `.svg`, `.ans` ou texto puro),
`fx.focus(path)`,
`fx.focus_back()`, `fx.push(...)`, `fx.pop(value)`, `fx.send(msg)` e `fx.cancel(name)` para um job em andamento.

`work` roda uma função ou um gerador numa thread, ou uma função async ou um gerador async no event loop. Cada
`yield` chama `on_progress`. Um job novo com o nome de um que está rodando toma o lugar dele. Um job sem
`on_error` mostra o erro num toast, então nenhuma falha passa em silêncio.

Jobs de thread dividem o pool de threads do loop. Um job que nunca termina leva `own_thread=True`, para não
ocupar uma delas, e `stop=True` para ser chamado como `fn(stop=event)`, um `threading.Event` ligado quando o job é
cancelado:

```python
def ping(stop):
    while not stop.wait(1):  # sleeps 1 s; a cancel wakes it at once
        yield measure()


def start(m):
    return m, fx.work(ping, name="ping", own_thread=True, stop=True, on_progress=pinged)
```

Quando o app termina, todos os jobs recebem o aviso de parar e os que têm thread própria ganham meio segundo para
terminar, de modo que o `finally` do job roda.

### Telas e seus próprios diálogos

`fx.push(model, view, update=None, on_close=fn)` abre uma tela com modelo, view e update próprios. `fx.pop(value)`
fecha a tela e chama `on_close(parent_model, value)`. Com `modal=True` a tela é um diálogo: esc, ctrl+c ou um
clique fora do `Modal` fecham com `fx.pop()`. Os diálogos prontos são escritos assim.

```python
from tuitela import Modal, fx


class Rename(Model):
    name: Field


def submitted(r: Rename, text: str):
    return r, fx.pop(text)


def rename_view(r: Rename):
    return Modal(Text("New name:"), Input(r.name, on_submit=submitted), title="Rename", width=40)


def renamed(m: Doc, text: str | None) -> Doc:
    return m if text is None else m.set(title=text)


@doc.key("f2", help="rename")
def open_rename(m: Doc):
    return m, fx.push(Rename(Field(m.title)), rename_view, on_close=renamed, modal=True)
```

### Timers

```python
class Stopwatch(Model):
    seconds: int = 0
    running: bool = True


ticks = Update()


@ticks.every(1, when="running")
def second(m: Stopwatch) -> Stopwatch:
    return m.set(seconds=m.seconds + 1)


@ticks.key("p", help="pause")
def pause(m: Stopwatch) -> Stopwatch:
    return m.set(running=not m.running)


def clock_view(m: Stopwatch):
    return Col(Text(f"{m.seconds}s"), Footer())


App(Stopwatch(), ticks, clock_view).run()
```

O App liga o timer quando `when=` fica verdadeiro e desliga quando fica falso. Não precisa de classe de mensagem
nem de thread.

### Submodelos: `mount` e `Scope`

Um app grande se divide em partes, cada uma com modelo, update e view. `update.mount(path, sub_update)` manda as
mensagens para o submodelo em `path`: os atalhos dele (no rodapé também), os timers e os callbacks trabalham
sobre ele. `Scope(child, path)` faz os widgets desenhados dentro dele trabalharem sobre esse submodelo.

```python
class Player(Model):
    volume: int = 5
    muted: bool = False


class Page(Model):
    draft: Field = Field()
    sent: tuple[str, ...] = ()


class Main(Model):
    player: Player = Player()
    left: Page = Page()
    right: Page = Page()


player = Update()


@player.key("+", help="louder", unless="muted")
def louder(p: Player) -> Player:
    return p.set(volume=p.volume + 1)


main = Update()
main.mount("player", player)  # `+` reaches m.player through `player`


def send_text(p: Page, text: str):  # works on a Page, not on Main
    return p.set(sent=(*p.sent, text), draft=Field()), fx.focus("draft")


def page_view(p: Page):
    return Col(Text(f"{len(p.sent)} sent"), Input(p.draft, on_submit=send_text))


def main_view(m: Main):
    pages = Row(Scope(page_view(m.left), "left", grow=1), Scope(page_view(m.right), "right", grow=1), gap=2)
    return Col(Text(f"volume {m.player.volume}"), pages, Footer())


App(Main(), main, main_view).run()
```

O caminho é um nome de campo, um caminho com pontos (`"pages.1"`) ou uma tupla (`("pages", 1)`). Também pode
ser uma propriedade do modelo, e assim a página aberta de uma galeria pode ser montada:
`update.mount(Shell.path, Shell.page_update)`. `update.mount(other)` junta outro `Update` no mesmo modelo, para
dividir um update grande por tela.

### Animação

Os widgets animados leem o relógio do App e pedem o próximo frame. Seu modelo não precisa de contador de frames
nem de mensagem de tick.

```python
from tuitela import Spinner
from tuitela.widget import Node, frame_now


class Blink(Node):
    """A dot that blinks twice a second, with no code in update."""

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 1, 1

    def _render(self, buf, rect) -> None:
        dot = "●" if frame_now(buf, 2) % 2 == 0 else " "
        buf.put(rect.x, rect.y, dot, self.style.cell, rect)


def busy_view(m: Stopwatch):
    return Row(Spinner(), Text(" working "), Blink(style="$warning"))


App(Stopwatch(), busy_view).run()
```

`Spinner`, `Shimmer`, `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`, `Clock` e `Timer` funcionam assim. `Tween`
(`ease="out"`; também "linear", "in", "in_out", "bounce" ou uma função sua), `pulse`, `blend` e `gradient` ajudam
com valores e cores. Tudo para escrever seu próprio widget fica em `tuitela.widget`: `Node`, `Widget`, `Component`,
`Buffer`, `Rect`, `frame_now`.

### Temas

As cores são tokens do tema: `$primary`, `$secondary`, `$success`, `$warning`, `$error`, `$fg`, `$muted`, `$bg`,
`$surface` e `$border`. Um estilo é uma string (`"bold $primary on $surface"`) ou um `Style`.

```python
from tuitela import Style, Theme


ember = Theme("ember", bg="#101010", surface="#1c1c1c", fg="#e0e0e0", muted="#808080", border="#303030",
              primary="#ff8800", secondary="#00aaff", success="#00c060", warning="#e0b000", error="#e04040")


def themed_view(m: Stopwatch):
    link = Text(("docs", Style(link="https://github.com/oornnery/tuitela")))  # a clickable link (OSC 8)
    return Col(Text("ember", style="bold $primary"), link)


App(Stopwatch(), themed_view, theme=ember).run()
App(Stopwatch(), themed_view, theme="nord").run()
```

São 13 temas prontos: `tokyo-night` (o padrão), `catppuccin-mocha`, `catppuccin-latte`, `dracula`, `everforest`,
`gruvbox`, `kanagawa`, `light`, `nord`, `one-dark`, `rose-pine`, `solarized-dark` e `solarized-light`. `ctrl+t`
abre o seletor de temas com prévia ao vivo; `fx.pick_theme()` faz o mesmo pelo código. O modo de cor (truecolor,
256, 16, nenhum) é detectado e o `NO_COLOR` é respeitado.

O tema, a borda padrão, o visual sólido, o modo de cor e o visual padrão de cada widget que tem mais de um (abas,
input, progresso, spinner, grade da tabela, guias da árvore, paginador) são o visual da biblioteca, guardado num
objeto só, `look`. A opção do próprio widget vence. `App(theme=, border=)` é um atalho para ele; dentro de um
update, `fx.look(...)` muda o visual e redesenha a tela inteira. O `L` da galeria abre um diálogo com todos.

```python
from tuitela import fx, look

look.set(theme="nord", border="rounded", solid=True, colors="256")
look.set(tabs="pill", input="box", grid="full", spinner="arc")  # todo Tabs, Input... que não diz
print(look.theme.name, look.border, look.solid, look.tabs)  # nord rounded True pill
print(look.choices["tabs"])  # ("line", "box", "pill"): what each of these accepts


def go_dark(m: Stopwatch):
    return m, fx.look(theme="dracula")
```

### Testes

`tuitela.testing.Tester` dirige o App inteiro sem terminal: foco, widgets, diálogos e toasts.

```python
from tuitela.testing import Tester, assert_snapshot

t = Tester(App(Signup(), signup_view), (60, 12))
t.click("name").type("Ada").press("enter")  # click a widget by the field path of its state
assert t.model.saved == ("Ada",) and "saved" in t.toasts
t.press("tab", "tab", "enter")  # the Remove button
assert t.model.saved == ()
assert_snapshot(t.app, 60, 12, "snapshots/signup.txt")
```

- `press`, `type`, `click(target)` (um id ou key, um ponto `(x, y)`, ou `click(text="Save")`), `scroll`, `paste`, `drag`, `hover`, `resize` e `send(msg)` dirigem o app;
  `batch(*msgs)` aplica mensagens lidas juntas, como numa leitura só do terminal.
- `t.model`, `t.dialog` (o modelo do diálogo aberto), `t.screen()`, `t.focus` e `t.toasts` leem o estado.
- `t.tick()` dispara uma vez cada timer `@update.every` ativo; os timers não rodam sozinhos.
- `Tester(app, cmds=True)` roda os cmds de thread, o `work` e o `init` do App na hora, até o fim.

`assert_snapshot(node_or_app, width, height, path)` compara o frame com um arquivo. Um arquivo que falta é
falha; para escrever ou reescrever os snapshots, use `TUITELA_UPDATE_SNAPSHOTS=1`.

O pilot dirige o event loop de verdade, sem terminal ou num terminal:

```python
async def script(pilot):
    await pilot.press("+")
    await pilot.press("+")
    await pilot.wait_for("value: 2")


final = App(Counter(), {"+": inc}, view).run(autopilot=script, headless=True)
assert final.count == 2
```

Um tour gravado: com `record=` e `tour=Tour()` o script roda em ritmo humano (`Tour(typing=0.08, step=0.6)`), e a
gravação mostra o ponteiro, uma ondulação a cada clique e as teclas pressionadas (`pointer=False` e
`captions=False` desligam). Sem gravação o mesmo script roda de uma vez.

```python
from pathlib import Path

from tuitela import Tour, cast_to_svg, export_gif

App(Counter(), {"+": inc}, view, record="tour.cast").run(autopilot=script, headless=True, tour=Tour())
Path("tour.svg").write_text(cast_to_svg("tour.cast"), encoding="utf-8")  # an animated SVG, nothing to install
export_gif("tour.cast", "tour.gif")  # a GIF, through the external `agg` when it is on PATH
```

Um arquivo de tour guarda os passos como dados, para a gravação ser refeita com um comando
(`uv run tuitela tour docs/tours/todo.toml`, Python 3.11 ou mais novo):

```toml
app = "../../examples/todo.py:Todos"   # a .py file or a module, and an App or the model's class in it
size = [60, 16]
cast = "todo.cast"                     # written beside the file, or in `--out DIR`
svg = "todo.svg"
steps = [
    { click = "draft" },
    { type = "buy milk" },
    { press = "enter" },
    { wait_for = "task added" },
    { screenshot = "todo-added.svg" },
]

[tour]
step = 0.6
```

Passos: `type`, `press` (uma tecla ou uma lista), `click` e `hover` (um id, ou uma lista como `["todos", 0]`),
`wait_for`, `pause` e `screenshot`.

### Desempenho

Só as células que mudaram são escritas, dentro de uma atualização sincronizada. Quando uma faixa de linhas
rola, o terminal move a faixa e só as linhas novas são enviadas. Uma enxurrada de mensagens de um worker é
desenhada no máximo 30 vezes por segundo, enquanto as teclas continuam desenhando na hora.

Para listas longas, `each(items, fn, *shared)` monta uma subárvore por item e a reaproveita enquanto o item (e
o `shared`) não mudam; `lazy(fn, *args)` faz o mesmo para uma parte cara da view:

```python
from tuitela import each, lazy


class Feed(Model):
    lines: tuple[str, ...] = tuple(f"message {i}" for i in range(10_000))
    compact: bool = False


def line_view(line: str, compact: bool):
    return Text(line if compact else f"· {line}")


def summary(count: int):
    return Text(f"{count:,} messages", style="$muted")


def feed_view(m: Feed):
    return Col(lazy(summary, len(m.lines)), Viewport(Col(*each(m.lines, line_view, m.compact)), grow=1))


App(Feed(), feed_view).run()
```

`List`, `Table`, `Tree` e `Log` desenham só as linhas visíveis; o editor modal e o `TextArea` leem só as linhas
na tela; o Markdown é processado por bloco e guardado em cache; um `Viewport` desenha só a sua janela. Um nó
montado nunca muda, e é isso que deixa esses caches seguros.

Para ver para onde vai o tempo, rode qualquer app com `TUITELA_PROFILE=1`: ele imprime o tempo de cada frame por
fase (view, render, diff, write) quando o app termina. `App(meter=True)` com um `FrameMeter()` na view mostra os
mesmos números ao vivo.

![O exemplo stress: todas as cargas ao mesmo tempo, com o medidor de frames](docs/images/stress.svg)

## Catálogo

Todos os nomes públicos, importados de `tuitela`. O demo (`uv run tuitela`) mostra cada widget ao vivo, com o
código.

**App e modelo**

- `App`: roda um modelo, um update e uma view; `run()` devolve o modelo final. `AppKeys`: as teclas dele (sair,
  seletor de temas, painel de ajuda `?` com todas as teclas ativas (`esc` fecha), paleta de comandos `ctrl+p`, captura de tela,
  gravação). `App(toasts="top-right", toast_bar=True)`: onde os toasts aparecem e uma barra do tempo que falta.
  `App(settings="myapp")` guarda o visual (tema, borda, looks dos widgets) entre execuções, na pasta de
  configuração do usuário, ou no arquivo que um `Path` indicar.
  `App(accessible=True)` (ou `TUITELA_ACCESSIBLE=1`): linhas simples que um leitor de tela acompanha.
  `run_inline`: um app pequeno logo abaixo do prompt.
- `Model`: base do estado (uma dataclass congelada com `.set`). `Field`: texto editável com cursor, seleção e
  desfazer.
- `Update`: decoradores `key`, `on`, `every`, `fallback` e `mount`.
- `Quit`, `fx.quit`: encerram o app (`fx.quit` pergunta antes quando há `confirm_quit`, que
  devolve o texto da pergunta ou um diálogo próprio, como `fx.choose`). `Resize`: o tamanho do
  terminal.
- Mensagens: `Key`, `Click`, `Release`, `MouseMove`, `Scroll`, `Paste`, `FocusIn`, `FocusOut`, `SetLook`.
- Ajudantes de tupla: `set_at`, `insert_at`, `remove_at`, `move` (`by=` passos ou `to=` uma posição), `clamp`,
  `approach`.
- Arrastar e soltar: `Drag`, `drag_ghost`, `dropped_paths`, `move_between`.

**Efeitos e diálogos**, todos em `fx` (`from tuitela import fx`)

- `fx.toast` (`Toast`, desenhado por `Toasts`); `fx.copy`; `fx.focus`, `fx.focus_back`; `fx.send`; `fx.push`,
  `fx.pop`; `fx.run`; `fx.look`; `fx.quit`.
- `fx.work`, `fx.cancel`: jobs em segundo plano.
- `fx.confirm`, `fx.prompt`, `fx.choose`, `fx.alert`, `fx.find`, `fx.menu`: perguntas e seletores.
- `fx.pick_file`, `fx.pick_date`, `fx.pick_color`, `fx.pick_theme`, `fx.settings` com `Setting` e `Change`;
  `ThemePicker`.

**Layout**

- `Row`, `Col`, `Stack`: lado a lado ou empilhado. `Wrap`: quebra em linhas novas. `Grid`, `Span`: células.
- `Dock`: bordas em volta de um corpo. `Fit`: o filho certo para a largura. `Align`, `Center`, `Spacer`:
  posicionamento.
- `Box`, `Panel` (`kind="warning"`: um aviso na cor do tipo), `Rule` (`border="dashed"`...): bordas, títulos,
  padding. `Viewport`: rolagem (a roda, shift+roda de lado com `sideways=True`, e as barras arrastadas com o
  mouse). `SplitPane`, `SplitPaneState`: dois painéis.
- `Collapsible`, `CollapsibleState`; `Tooltip`; `Layers`, `Modal`: desenhar por cima.
- `Menu`, `MenuItem`, `MenuState`: barra de menu ou lista com submenus. `Scope`: uma view sobre um submodelo.

**Entrada**

- `Input` (`password=`, `mask=`, `prefix=`, `suffix=`; `look="box"`, `"underline"` ou `"filled"` com `label=`;
  `unmask`), `TextArea` (tab indenta, enter mantém a indentação; shift+tab sempre sai dele).
- `Button` (`link="https://..."`: um link que recebe foco), `Clickable`, `Checkbox`, `Switch`, `Slider`, `RadioGroup`.
- `Select`, `SelectState`; `Autocomplete`, `AutocompleteState`; `Tags`, `TagsState`; `Calendar`, `CalendarState`.
- `Form`, `FormState`, `FormItem`, `FormField`: formulários declarativos com validação; `kind="multi"` (uma
  tupla de opções) e `page=` (um formulário em etapas, com Voltar e Avançar).
- `KeyValueEditor`, `KeyValueState`, `KeyValueRow`: linhas chave-valor editáveis.
- `ModalEditor`, `ModalEditorState`, `EditorCommand`: um editor no estilo do Vim.

**Dados**

- `List`, `ListState` (`multi=True` para caixas de seleção; cabeçalhos `ListGroup` e separadores `None`,
  `disabled=`, `filter=True`); `Table`, `TableState` (ordena, edita, arrasta linhas; `cursor="cell"` ou
  `"column"`, `fixed_columns=`, `fixed_rows=`, `footer=`, `widths=`, `min_col=`, `grid="full"`...; uma célula pode
  ser um nó: `Text("up", badge="success")`, `Sparkline(values)`).
- `Tree`, `TreeNode`, `TreeState` (`guides="bold"`...), com `file_roots`, `json_tree` e `ast_tree`.
- `Tabs` (`body=` a página da aba ativa, `look="box"` ou `"pill"`, `vertical=True`; uma linha com mais abas do que
  cabem rola para manter a ativa à vista; `trailing=` um item depois da última aba, como um "+" que abre uma
  nova); `Finder`, `FinderState`,
  `fuzzy_match`; `Log`, `LogState`, `LogHandler` e `Logged` (o módulo `logging` num `Log`);
  `Markdown` (`toc=True`: os títulos ao lado); `Code` (`marks=` na margem).
- `Pretty` (qualquer valor Python), `Traceback` (uma exceção), `Bullets` (listas com •, 1., a., i.).

**Feedback**

- `Progress` (`look="line"` ou `"segments"`; linhas de `Task` com contagem, velocidade e ETA), `Spinner`
  (`kind="arc"`...), `Gauge`, `Sparkline`, `BarChart` e `LineChart` (`format="{:.0f} ms"` para os
  valores; `LineChart(legend=)` dá nome às séries), `Heatmap`.
- `BigText`, `Shimmer`, `Diff` (`side_by_side=True`), `Paginator`, `Stepper`.
- `Timer`, `TimerState`, `format_duration`; `FrameMeter`.

**Moldura**

- `Header`, `Clock`, `Footer`, `Help`, `Breadcrumbs`. `Header(title, left=, center=, right=)` aceita um nó, um
  texto ou vários em cada lugar: botões de voltar, um campo de busca, um estado e ações. O `Footer()` esmaece o atalho cuja tecla o widget focado pega
  antes (um campo de texto a digita); um clique ainda o executa. Um atalho com `keep=True` não é esmaecido.

**Efeitos visuais**

- `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`.

**Gráficos**

- `Canvas`, `Plot`; `Image` (PNG, GIF, PPM, SVG; `protocol="auto"`, "blocks", "kitty", "sixel" ou "iterm2"), `Bitmap`,
  `Pixels`;
  `QRCode`.
- `Diagram`, `Graph`, `GraphNode`, `GraphEdge`, `GraphView`, `Sequence`, `SequenceView`. Uma sequência também é uma
  escada de chamada: `message`, `reply`, `note` e `stream` (uma linha de mão dupla) aceitam `aside="+0.213"` e `style=`,
  e `SequenceView(calls, selected_step=m.step, on_pick_step=show)` marca um passo com ↑/↓ ou um clique. Dentro de
  `Viewport(..., anchor="bottom")` ela acompanha a escada que cresce e mantém o passo marcado visível;
  `sticky=True` mantém os participantes no topo, `gap=1` põe uma linha em branco acima de cada passo e
  `calls.detail("Alice", "10.0.0.1")` uma segunda linha na caixa do participante. `compact=True` desenha um passo por
  linha, com o texto na seta e os participantes sem caixa, em toda a largura. `detail=` em uma mensagem é uma linha
  discreta abaixo da seta, para um endereço ou um codec.
- `NodeEditor`, `NodeEditorState`, `NodeBox`, `Wire`.

**Terminal**

- `Terminal`, `TerminalState`: um shell ou qualquer programa dentro de um widget (Linux, macOS e
  Windows 10 1809 ou mais novo, pelo ConPTY).

**Desenho e estilos**

- `Text` (`badge="success"`: um chip), `markup`: texto com estilo. `each`, `lazy`: subárvores em cache. `render`,
  `render_to_string`,
  `save_frame`.
- `Style`; `Theme`, `THEMES`.
- `look`: o tema, a borda padrão, o visual sólido, o modo de cor e o visual padrão de cada widget
  (`look.set(...)`, `look.theme`, `look.tabs`...).
- `Tween`, `Spring` (um valor que segue o alvo), `pulse`, `blend`, `gradient`.
- `Pilot`: dirige um App rodando (veja [Testes](#testes)).

**Seus próprios widgets**, em `tuitela.widget` (`from tuitela.widget import Node, Widget`)

- `Node`, `Widget`, `Component`: as bases. `Buffer`, `Rect`: o que o `_render` recebe. `frame_now`: animação.
- `BrailleCanvas`, `Copies` (um alvo de clique que copia), `slide`, `area_text`, `decode_png`, `decode_gif`, `decode_ppm`, `decode_svg`.

## Exemplos

Rode a partir de um clone do repositório. Todos os prints e animações estão na [galeria](docs/README.md).

**Counter** (`uv run python examples/counter.py`): o primeiro app, lá em cima. `+` e `-` ou os botões mudam o
valor, que fica vermelho abaixo de zero.

![Counter: as teclas, depois os botões](docs/images/counter-demo.gif)

[Imagem parada](docs/images/counter.svg)

**Todo** (`uv run python examples/todo.py`): uma lista, um campo de texto, um diálogo de confirmação, o foco
mudando de lugar e um desfazer para a tarefa que acabou de ser excluída.

![Todo: adicionando uma tarefa, marcando e limpando as concluídas](docs/images/todo-demo.gif)

[Imagem parada](docs/images/todo.svg)

**Pomodoro** (`uv run python examples/pomodoro.py`): ciclos de foco e pausa com `@update.every`, `BigText`, um
`Progress` com gradiente e um `Slider` para a duração. A cada quatro ciclos a pausa é longa.

![Pomodoro: um ciclo de um minuto, parado e depois pulado até a pausa](docs/images/pomodoro-demo.gif)

**Countdown** (`uv run python examples/countdown.py`): vários timers ao mesmo tempo, com nome quando você
digita um (`tea 3:00`), dígitos grandes ou um arco, e fogos quando um termina.

![Countdown: um timer pronto e um personalizado, dígitos e depois o arco, fogos no final](docs/images/countdown-demo.gif)

**Explorer** (`uv run python examples/explorer [pasta]`): uma árvore de arquivos com prévia de imagem, código,
Markdown e hex, favoritos, tamanhos e ações de arquivo protegidas. A prévia acompanha um arquivo que outro programa
altera.

![Explorer: um arquivo de texto, Markdown, uma imagem e código na prévia](docs/images/explorer-demo.gif)

[Imagem parada](docs/images/explorer.svg)

**Monitor** (`uv run python examples/monitor`): um gráfico por métrica (núcleos, memória, rede, discos) e uma
tabela ou árvore de processos, lidos do `/proc` no Linux e simulados nos outros sistemas.

![Monitor: leituras ao vivo, a árvore de processos e um filtro](docs/images/monitor-demo.gif)

[Imagem parada](docs/images/monitor.svg)

**Editor** (`uv run python -m examples.editor [arquivo]`): um editor modal com buffers, árvore de arquivos,
busca de arquivos e busca no projeto. Ele pergunta antes de gravar por cima de um arquivo que mudou no disco; `:e!` lê
o arquivo de novo.

![Editor: uma edição, a árvore de arquivos e uma substituição](docs/images/editor-demo.gif)

[Imagem parada](docs/images/editor.svg)

**Pipeline** (`uv run python examples/pipeline.py`): fluxo de dados no editor de nós. Caixas e fios se movem com
o mouse ou as teclas, e cada valor é recalculado quando algo muda.

![Pipeline: um número muda, depois uma caixa é adicionada e desfeita](docs/images/pipeline-demo.gif)

**Terminal** (`uv run python examples/terminal.py`): seu shell dentro de um painel (`cmd.exe` no Windows).

![Terminal: alguns comandos em um shell](docs/images/terminal-demo.gif)

**Mux** (`uv run python examples/mux.py`): um multiplexador de terminal com divisões, abas, zoom e digitação em
todos os painéis de uma vez.

![Mux: uma divisão à direita, outra abaixo, um comando em cada painel e um zoom](docs/images/mux-demo.gif)

**Inline** (`uv run python -m examples.inline [nome]`): UIs pequenas dentro de um script comum: confirmar,
listas, texto, entrada mascarada, senha, progresso, spinner e tabela. Sem nome, rodam uma depois da outra.

![Inline: uma pergunta, uma escolha e uma barra de progresso dentro de um script comum](docs/images/inline-demo.gif)

**Stress** (`uv run python examples/stress.py`): uma tabela de 100.000 linhas, um log recebendo milhares de
linhas por segundo, gráficos a 60 fps e um documento Markdown longo, tudo ao mesmo tempo, com o medidor de
frames.

![Stress: todas as cargas ao mesmo tempo, com o medidor de frames](docs/images/stress-demo.gif)

[Imagem parada](docs/images/stress.svg)

**Chat** (`uv run --group chat python -m examples.chat`): um chat com IA que transmite as respostas, menciona
arquivos com `@`, roda `/comandos` e pergunta antes de gravar arquivos ou rodar comandos. Precisa de
`OPENROUTER_API_KEY`; as ferramentas de arquivo ficam dentro da pasta da conversa, e os comandos começam nela.

Várias conversas rodam ao mesmo tempo, cada uma no seu projeto: `ctrl+n` abre uma enquanto as outras continuam,
`alt+↑` e `alt+↓` passam de uma para outra, `ctrl+g` acha uma e `/project` abre outra pasta. A lista à esquerda (a
partir de 134 colunas; numa tela menor, uma linha com o resumo) diz o que cada agente está fazendo: Working, Needs
input, Ready for review, Failed ou Idle.

O assistente passa trabalho a três subagentes (um explorer e um reviewer que só leem, e um worker que grava) e deixa
comandos rodando, como um servidor de desenvolvimento. A seção Tasks, à direita, e `/tasks` mostram o que cada um está
fazendo, com um botão para parar; os comandos param quando o chat fecha. Agentes de conversas diferentes escrevem um
para o outro: uma mensagem acorda um que está parado, até cinco vezes seguidas enquanto você não escreve, e o que ele
faz nessa hora sempre pergunta antes, seja qual for o modo da conversa.

`f6` abre os arquivos do projeto ao lado da conversa (no lugar dela com menos de 114 colunas): a árvore e as prévias
do exemplo explorer, e `enter` ou `/edit` abre um arquivo no editor modal, que só abre e grava dentro do projeto. Um
arquivo aberto acompanha o que o agente grava; um com mudanças não salvas fica como está, e salvar pergunta antes.
`f7` é o modo foco: só a conversa, os arquivos quando estão abertos, o campo e o modo de permissão.

O painel da direita (`ctrl+b`) mostra quanto do contexto está em uso, o plano que o assistente escreveu, as tarefas, os
arquivos que ele mudou e leu, as ferramentas que usou, as instruções que segue e o que ele lembra. Um arquivo mudado
abre o diff, e a conversa fica em Ready for review até você olhar todos. As instruções são o `AGENTS.md` ou o
`CLAUDE.md` do projeto. A memória é uma pasta de notas por projeto, guardada em `~/.local/state/tuitela-chat`, fora do
repositório; em `read-only` uma nota nova pergunta antes. Numa tela estreita, sem o painel, `/plan`, `/tasks`,
`/changes` e `/memory` abrem as mesmas coisas.

`f8` abre o painel de debug: cada pedido ao modelo, resposta e ferramenta do assistente e dos subagentes, com o tempo que
levou; um clique num passo mostra o texto completo, até 8.000 caracteres.

![Chat: o assistente trabalhando, com o plano, os arquivos que mudou e o painel de debug](docs/images/chat-agent.svg)

![Chat: o logo de abertura, o menu / e o seletor /model](docs/images/chat-demo.gif)

[Imagem parada](docs/images/chat.svg)

**Jogos**, cada um num arquivo: modelo, teclas e timers, e um tabuleiro desenhado por um `Node` próprio.

- **Snake** (`uv run python examples/snake.py`): setas, WASD ou hjkl; acelera conforme come; `b` troca entre
  paredes e atravessar.
- **Merge** (`uv run python examples/merge.py`): deslize peças iguais para juntá-las num tabuleiro 4x4; `u`
  volta até 50 lances.
- **Blocks** (`uv run python examples/blocks.py`): peças caindo, com a sombra de onde caem, as três próximas
  peças, uma peça guardada e linhas que somem.

![Snake: a cobra vai atrás da comida](docs/images/snake-demo.gif)
![Merge: peças deslizam e se juntam em maiores](docs/images/merge-demo.gif)
![Blocks: peças movidas, giradas e soltas no poço](docs/images/blocks-demo.gif)

## O demo

`uv run tuitela` (ou `tuitela` depois de `pip install tuitela`) abre uma galeria com 64 páginas: cada widget e
suas opções, ao vivo, ao lado do código que o desenha. O campo de busca (`ctrl+p`) acha uma página ou um
comando, `ctrl+b` recolhe o menu para os ícones, `alt+↑` e `alt+↓` abrem a página anterior e a próxima,
`ctrl+t` troca o tema e `f12` salva um SVG da tela. A
[referência](docs/README.md#reference) (em inglês) traz cada página com uma animação dela em uso e o código de
exemplo.

| | |
|---|---|
| ![Texto e estilos](docs/images/demo-text.svg) | ![Layout](docs/images/demo-layout.svg) |
| ![Formulário](docs/images/demo-form.svg) | ![Tabela](docs/images/demo-table.svg) |
| ![Gráficos](docs/images/demo-charts.svg) | ![Desenho](docs/images/demo-graphics.svg) |
| ![Painel](docs/images/demo-dashboard.svg) | ![Um diálogo de confirmação sobre uma página](docs/images/demo-dialog.svg) |

## Situação

O tuitela é novo: versão 0.x, e a API ainda pode mudar. O que existe: o núcleo Elm, a ligação automática e o
foco, todos os widgets do catálogo, diálogos, workers, temas, mouse e seleção, apps inline, o driver de testes,
snapshots e os exemplos acima. O que falta ou tem limites:

- um app que lê o texto inteiro de um `Field` enorme a cada edição faz uma cópia por edição; só digitar não copia.

O [ROADMAP.md](ROADMAP.md) tem a lista completa.

## Como contribuir

Veja o [CONTRIBUTING.md](CONTRIBUTING.md) para preparar o ambiente, rodar as verificações e seguir as
convenções. Agentes de IA começam pelo [AGENTS.md](AGENTS.md).

## Licença

MIT. Veja [LICENSE](LICENSE).
