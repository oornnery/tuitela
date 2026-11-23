# tela

Framework de TUI em Python puro (3.10+, sem dependências) com arquitetura Elm: um model imutável, um `update`
que recebe mensagens e uma `view` que devolve a árvore de widgets.

Os objetivos:

- **Bonito**: temas com tokens (`$primary`, `$muted`...), bordas arredondadas, gradientes, sombras e animação.
- **Simples**: estado imutável, `Update` com decoradores e efeitos prontos (diálogos, toasts, área de
  transferência). O estado dos widgets se liga ao model com uma linha (`update.bind("nome")`).
- **Rápido**: render por diff (só as células que mudaram vão para o terminal), com synchronized output.

Roda no Linux, no macOS e no Windows 10+.

## Rodar

```bash
uv run tela                                        # galeria: cada recurso com exemplo vivo e código
uv run python examples/counter.py                  # o menor app possível
uv run python examples/todo.py                     # lista de tarefas
uv run python examples/pomodoro.py                 # relógio grande, animação e assinaturas
uv run python examples/explorer.py                 # árvore de arquivos, breadcrumbs e prévia com cores
uv run python examples/monitor.py                  # CPU, memória e processos com gráficos ao vivo
uv run --group chat python examples/chat           # chat com IA (precisa de OPENROUTER_API_KEY)
uv run --group dev pytest -q                       # testes
uv run python bench.py                             # custo por frame
```

## Exemplo

```python
from tela import App, Confirmed, Footer, Model, Panel, Update, center, col, confirm, markup, quit, toast


class Counter(Model):
    count: int = 0


update = Update()


@update.key("+", "up", help="soma")
def inc(m: Counter):
    return m.set(count=m.count + 1), toast(f"agora {m.count + 1}")


@update.key("q", help="sai")
def ask_quit(m: Counter):
    return m, confirm("Sair?", tag="sair")


@update.on(Confirmed, tag="sair")
def bye(m: Counter):
    quit()


def view(m: Counter):
    return col(
        center(Panel(markup(f"valor: [bold $primary]{m.count}[/]"), title="Contador", focused=True), grow=1),
        Footer(update),
    )


App(Counter(), update, view, theme_key="ctrl+t").run()
```

`update(model, msg)` devolve o model novo ou `(model, cmd)`. Um cmd pode ser uma função comum (roda numa
thread), uma função async, um gerador async (cada `yield` vira uma mensagem), um efeito ou uma lista disso tudo.

## Update: decoradores, `bind`, `focus` e `mount`

```python
@update.key("ctrl+s", help="salva", when=lambda m: m.sujo)    # atalho; aparece no Footer(update)
@update.on(Click, target=("itens", int))                       # padrões: igualdade, tipo, tupla ou função
update.bind("nome")                                            # Field, Selection, TagsState... tratam as teclas
update.bind("cidade", args=lambda m: (CIDADES,))               # Suggest recebe os itens
update.focus("foco")                                           # tab/shift+tab e clique no id movem o Focus
update.mount(lambda m: m.lista, lambda m, s: m.set(lista=s), lista_update)   # sub-model com Update próprio
```

O primeiro handler que casa vence; um handler que devolve `None` passa a mensagem adiante. Os atalhos (`key`)
vêm antes dos handlers `on`. `update.help()` e `Footer(update, model=m)` mostram os atalhos ativos.

## Efeitos e diálogos

```python
return m, toast("salvo", "success")                    # aviso que some sozinho
return m, confirm("Apagar?", danger=True, tag="apagar")    # Confirmed("apagar") ou Cancelled("apagar")
return m, choose("Formato?", ["csv", "json"], tag="fmt")   # Picked("fmt", "json")
return m, prompt("Nome?", tag="nome")                  # Prompted("nome", texto)
return m, palette(["abrir", "salvar"], tag="cmd")      # paleta com busca aproximada
return m, alert("Feito.", title="Info")                # Closed("alert")
return m, pick_theme()                                 # seletor de tema com prévia
return m, pick_file(".", tag="arq")                    # Picked("arq", Path); only_dirs=True escolhe pasta
return m, pick_file(".", save=True, name="notas.txt")   # salvar: pede o nome e confirma antes de sobrescrever
return m, settings([Setting("md", "Markdown", m.md), Setting("modo", "Modo", m.modo, options=MODOS)])
#   cada mudança manda Changed(tag, key, value) na hora; esc manda Closed(tag)
return m, pick_date(tag="dia")                         # Picked("dia", date)
return m, pick_color("#7aa2f7", tag="cor")             # Picked("cor", "#rrggbb")
return m, menu(["Abrir", ("Copiar", "ctrl+c"), None, "Apagar"], tag="ctx", at=(msg.x, msg.y))
return m, menu(["Abrir", ("Exportar", ["PNG", "SVG"])], at=(x, y))           # (rótulo, [itens]) é um submenu
return m, [copy(m.texto.copy()), toast("copiado")]     # área de transferência (OSC 52)
```

As respostas chegam como mensagens (`Confirmed`, `Cancelled`, `Picked`, `Prompted`, `Closed`) com o `tag` que
você passou: `@update.on(Picked, tag="cor")`. `send(msg)` entrega uma mensagem sua.

## Assinaturas

```python
@dataclass(frozen=True)
class Tick: ...

App(Relogio(), update, view, subscriptions=lambda m: [every(0.1, Tick())] if m.rodando else [])
```

O App liga e desliga os timers sozinho, comparando a lista a cada mensagem.

## Ajudas de estado

Todas são models imutáveis com `handles(msg)` e `handle(msg)`, prontas para `update.bind`:

```python
class Tela(Model):
    texto: Field = Field(multiline=True)        # ctrl+z/ctrl+y, shift+setas, ctrl+←/→, ctrl+a, find("x")
    lista: Selection = Selection(count=10)      # ↑/↓, j/k, home/end, pgup/pgdn
    cidade: Suggest = Suggest(fuzzy=True)       # Autocomplete
    tags: TagsState = TagsState(tags=("python",))
    dia: DateState = DateState()                # Calendar: setas, pgup/pgdn, t (hoje)
    foco: Focus = Focus(("busca", "lista"))     # m.foco.is_on("busca")
    dados: Resource = Resource.loading()        # load(fn, "dados") -> Loaded("dados", resource)
    arrasto: Drag = Drag(accepts=("afazer", "feito"))
```

`m.texto.find("estudar")` seleciona a próxima ocorrência; `m.texto.copy()` devolve o trecho selecionado.

## Componentes

| Grupo | Classes |
|---|---|
| Layout | `Row`, `Col`, `Box`, `Panel` (`dim=True`), `Grid`, `Center`, `Spacer`, `Rule`, `Stack`, `Viewport`, `Collapsible`, `Layers`, `Overlay`, `Modal` (com sombra), `SplitPane` |
| Moldura | `Header`, `Footer`, `Help`, `Breadcrumbs`, `Toast`, `Toasts`, `Tooltip`, `Menu`, `MenuItem` |
| Texto | `Text`, `Markdown` (tabelas, código colorido e links), `Code`, `BigText`, `Shimmer` |
| Navegação | `ListView`, `Table`, `Tabs`, `ClosableTabs`, `Tree`, `TreeNode`, `JsonView`, `Select`, `Paginator`, `Stepper` |
| Formulário | `Input`, `TextArea`, `Autocomplete`, `FormField`, `Checkbox`, `Switch`, `Slider`, `Tags`, `Button`, `RadioGroup`, `MultiSelect`, `KeyValueEditor`, `ThemePicker` |
| Indicadores e gráficos | `Progress`, `Sparkline`, `BarChart`, `LineChart`, `Spinner`, `Gauge`, `Heatmap`, `Calendar`, `Diff`, `Canvas`, `BrailleCanvas`, `Plot`, `QRCode`, `Image`, `Bitmap`, `Pixels` |
| Estado | `Model`, `Field`, `Selection`, `Suggest`, `TagsState`, `DateState`, `Focus`, `Resource`, `Drag`, `SplitState`, `MenuState`, `MultiSelectState`, `KeyValueState`, `KeyValueRow`, `Stopwatch`, `Countdown` |
| Animação | `Tween`, `linear`, `ease_in`, `ease_out`, `ease_in_out`, `bounce`, `pulse`, `blend`, `gradient`, `approach` |

Barra de menus e tabela a partir de dados:

```python
barra: MenuState = MenuState(items=[("Arquivo", ["Novo", ("Salvar", "ctrl+s")]), ("Ajuda", ["Sobre"])],
                             horizontal=True, id="barra")      # no model
Menu(m.barra)                                                  # na view; o submenu aberto flutua por cima
item = m.barra.picked(ev)                                      # no update, antes de update.bind("barra")

Table.from_records([{"nome": "ana", "idade": 31}])             # dicts ou dataclasses; números à direita
Table.from_csv(Path("dados.csv"), align=("left", "right"))     # ou o texto do CSV
```

Todo widget é uma classe. `row`, `col`, `box`, `center`, `spacer`, `layers` e `spinner` são apelidos em minúsculas,
para a view ficar com menos ruído.

## Seu próprio widget

Herde de `Component` e devolva a árvore em `build()`:

```python
class Stat(Component):
    def __init__(self, title: str, value: str, **layout):
        super().__init__(**layout)
        self.title, self.value = title, value

    def build(self):
        return Panel(Text(self.value, style="bold $primary"), title=self.title)
```

## Temas, cores e links

```python
App(model, update, view, theme="nord", theme_key="ctrl+t")     # tema inicial e seletor com prévia
send(SetTheme("gruvbox"))                                      # troca direto
Theme("meu", bg="#101010", surface="#1c1c1c", fg="#e0e0e0", muted="#808080", border="#303030",
      primary="#ff8800", secondary="#00aaff", success="#00c060", warning="#e0b000", error="#e04040")
Style(fg="$error", strike=True) | "italic"                     # estilos com tokens; "bold $primary on $surface"
Text(("documentação", Style(link="https://example.com")))      # link clicável (OSC 8)
color_mode()                                                   # "truecolor", "256", "16" ou "none"
```

O modo de cor é detectado pelo terminal; `set_color_mode("256")` força outro. Links em `Markdown`
(`[texto](https://...)`) também viram clicáveis; só `http`, `https` e `mailto` passam (`safe_link`).

## Arrastar e soltar

```python
@update.on((Click, MouseMove, Release))
def arrasta(m, msg):
    if not m.arrasto.handles(msg):
        return None
    d = m.arrasto.handle(msg)
    listas = move_between({"afazer": m.afazer, "feito": m.feito}, *d.dropped) if d.dropped else {}
    return m.set(arrasto=d, **listas)
```

Na view: `ListView(m.afazer, drag=m.arrasto, id="afazer")`, `Tabs(abas, drag=...)` (reordene com `reorder`) e
`layers(tela, drag_ghost(m.arrasto, "movendo"))`. Arquivos arrastados do gerenciador de arquivos para o terminal
chegam como `Paste`; `dropped_paths(msg.text)` devolve os caminhos.

## Testes

```python
from tela.testing import Tester, assert_snapshot, press

m = press(update, Model(), "a", *"leite", "enter")          # só o update
t = Tester(App(Model(), update, view))                       # o App inteiro: diálogos, toasts, send
t.press("q").press("left", "enter"); assert not t.running
t.click("salvar"); assert "salvo" in t.toasts[-1]
assert_snapshot(view(m), 60, 12, "tests/snapshots/todo.txt", colors=True)
```

Para regravar os snapshots, rode `TELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest`.

## Ferramentas de desenvolvimento

- `App(..., hot_reload=True)` recarrega `view` e `update` quando o arquivo muda, sem perder o model.
- `App(..., screenshot_key="f12")` salva um SVG da tela; `tela.render.export.to_svg(buffer)` faz o mesmo direto.
- `uv run python bench.py` mede o custo por frame (`--json` para comparar).

## Chat de exemplo

`examples/chat/` é um chat no estilo Claude Code, feito com Pydantic AI, Pydantic AI Harness e OpenRouter:

- respostas em streaming, com o pensamento do modelo recolhido por resposta;
- `@arquivo` para citar arquivos e `/comandos` (`/model` lista todos os modelos da API);
- ferramentas do harness: `FileSystem`, `Shell`, `AskUser` e `CurrentTime`, mais a busca DuckDuckGo;
- permissões: `/permissions` escolhe entre `read-only`, `auto` e `full`;
- histórico: `↑`/`↓` traz prompts anteriores, e `/resume` retoma conversas salvas em `~/.local/state/tela-chat`.

`agent/` não importa o tela, e `ui/` fala com o agente só por mensagens.
