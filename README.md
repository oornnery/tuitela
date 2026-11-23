# tela

Framework de TUI em Python puro (3.10+, sem dependências) com arquitetura Elm.

- **Estado imutável**: `Model` vira dataclass congelada, com `.set()` para gerar cópias.
- **`Update` com decoradores**: `@update.key("q")`, `@update.on(Click, target="salvar")`, `when=` para depender do estado.
- **Efeitos prontos**: `toast`, `confirm`, `choose`, `prompt`, `palette`, `alert` e `pick_theme`. O App abre o diálogo e devolve a resposta como mensagem.
- **Assinaturas**: `every(0.1, Tick())` liga e desliga sozinha conforme o estado.
- **Temas com tokens**: `"$primary"`, `"$muted"`, `"$surface"`... São cinco temas, com seletor e prévia (`theme_key="ctrl+t"`).
- **Estilos pythônicos**: `Style(fg="$primary", bold=True)`, `"bold $primary on $surface"` ou `a | b`.
- **Layout**: `row`/`col` com `grow`, `width="30%"`, `min_width`/`max_width` e `align`, além de `Grid`, `layers` e `Viewport`.
- **Mouse**: `Click`, `Scroll` e `MouseMove`, com `target` preenchido pelo `id` do nó.
- **Render por diff**: só as células que mudaram vão para o terminal, com synchronized output.
- **Linux, macOS e Windows 10+.**

## Rodar

```bash
uv run tela                                        # galeria: cada recurso com exemplo e código
uv run python examples/todo.py                     # lista de tarefas
uv run python examples/counter.py                  # o menor app possível
uv run python examples/pomodoro.py                 # relógio grande, animação e assinaturas
uv run python examples/explorer.py                 # árvore de arquivos, breadcrumbs e prévia com cores
uv run python examples/monitor.py                  # CPU, memória e processos com gráficos ao vivo
uv run --group chat python examples/chat           # precisa de OPENROUTER_API_KEY
uv run python bench.py
uv run --group dev pytest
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

### O ciclo

`update(model, msg)` devolve o novo model ou `(model, cmd)`. Um cmd pode ser:

- uma função async;
- uma função comum, que roda numa thread;
- um gerador async, em que cada `yield` vira uma mensagem (streaming);
- um efeito;
- uma lista disso tudo.

Os efeitos são `send(msg)`, `toast(...)`, `confirm(...)`, `choose(...)`, `prompt(...)`, `palette(...)`, `alert(...)` e `pick_theme()`. As respostas chegam como `Confirmed`, `Cancelled`, `Picked`, `Prompted` e `Closed`, todas com o `tag` que você passou.

`App(..., subscriptions=lambda m: [every(0.1, Tick())] if m.ocupado else [])` liga e desliga os timers sozinho.

No `Update`, o primeiro handler que casa vence. Um handler que devolve `None` passa a mensagem adiante. Os padrões casam por igualdade, tipo (`target=("item", int)`), tupla ou função. `update.help()` e `Footer(update, model=m)` mostram os atalhos ativos.

## Texto e estilo

```python
Text(("tela", "bold $primary"), " · tarefas", style="$muted")   # trechos com estilos
markup("[bold $primary]tela[/] [$muted]· tarefas")             # markup só para texto seu
Style(fg="$error", strike=True) | "italic"                      # junta estilos
Code(fonte, language="python", highlight_lines={3})             # destaque de sintaxe
```

## Componentes

| Grupo | Classes |
|---|---|
| Layout | `Row`, `Col`, `Box`, `Panel`, `Grid`, `Center`, `Spacer`, `Rule`, `Viewport`, `Collapsible`, `Layers`, `Overlay`, `Modal` |
| Moldura | `Header`, `Footer`, `Help`, `Breadcrumbs` |
| Texto | `Text`, `Markdown` (com código colorido), `Code`, `BigText`, `Shimmer` |
| Navegação | `ListView`, `Table`, `Tabs`, `Tree`, `JsonView`, `Select`, `Paginator` |
| Formulário | `Input` (senha, prefixo, sufixo), `TextArea` (números de linha, `language=`), `Autocomplete`, `FormField`, `Checkbox`, `Switch`, `Slider`, `Tags`, `Button` |
| Indicadores | `Progress` (com gradiente), `Sparkline`, `BarChart`, `LineChart` (braille), `Spinner`, `Calendar`, `Diff` |
| Estado | `Model`, `Field`, `Selection`, `Suggest`, `TagsState`, `FocusRing` |
| Animação | `Tween`, `ease_in`/`ease_out`/`ease_in_out`/`bounce`, `pulse`, `blend`, `gradient`, `approach` |

Todo widget é uma classe. `row`, `col`, `box`, `center`, `spacer`, `layers` e `spinner` são só apelidos em minúsculas das classes, para a view ficar com menos ruído.

Para criar o seu, herde de `Component` e devolva a árvore em `build()`:

```python
class Stat(Component):
    def __init__(self, title: str, value: str, **layout):
        super().__init__(**layout)
        self.title, self.value = title, value

    def build(self):
        return Panel(Text(self.value, style="bold"), title=self.title)
```

Dropdowns (`Select`, `Autocomplete`) flutuam por cima do resto da tela sem empurrar o layout. Texto colado chega como um `Paste` só (não uma tecla por caractere), e `copy(texto)` manda para a área de transferência.

`Field` e `Selection` tratam as teclas por você: `m.set(nome=m.nome.handle(key))`. O `Input(m.nome)` aceita o `Field` direto.

## Temas

`App(..., theme="nord")` escolhe o tema inicial. `theme_key="ctrl+t"` abre o seletor com prévia em qualquer app. `pick_theme()` abre o mesmo seletor a partir do update. `send(SetTheme("gruvbox"))` troca o tema direto. Um tema próprio é um `Theme(...)` com as dez cores.

## Ferramentas de desenvolvimento

- `App(..., hot_reload=True)` recarrega `view` e `update` quando o arquivo muda, sem perder o model.
- `App(..., screenshot_key="f12")` salva um SVG da tela. `tela.export.to_svg(buffer)` faz o mesmo direto.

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

## Chat de exemplo

`examples/chat/` é um chat no estilo Claude Code, feito com Pydantic AI, Pydantic AI Harness e OpenRouter:

- respostas em streaming, com o pensamento do modelo recolhido por resposta;
- `@arquivo` para citar arquivos e `/comandos` (`/model` lista todos os modelos da API);
- ferramentas do harness: `FileSystem` (ler, buscar e editar dentro da pasta), `Shell` (comandos), `AskUser` (o modelo faz perguntas de múltipla escolha) e `CurrentTime`, mais a busca DuckDuckGo;
- permissões pelo `Permissions` do harness: `/permissions` escolhe entre `read-only` (pergunta antes de escrever e de rodar comandos), `auto` (pergunta só comandos arriscados) e `full`;
- histórico: `↑`/`↓` traz prompts anteriores, e `/resume` retoma conversas salvas em `~/.local/state/tela-chat`.

O código fica em duas pastas: `agent/` não importa o tela, e `ui/` fala com o agente só por mensagens.

| Pasta | Arquivo | O que faz |
|---|---|---|
| `agent/` | `build.py` | monta o `Agent` com as capacidades do harness |
| `agent/` | `bridge.py` | pedidos do agente para uma pessoa (permissão, pergunta), por fila e futures |
| `agent/` | `stream.py` | roda uma pergunta e entrega eventos e pedidos como mensagens |
| `agent/` | `models.py`, `store.py`, `config.py` | lista de modelos, histórico em disco, modelo e instruções |
| `ui/` | `state.py`, `update.py`, `view.py` | o ciclo Elm do chat |
| `ui/` | `commands.py`, `mentions.py`, `config.py` | `/comandos`, popup, `@arquivo` e símbolos |
