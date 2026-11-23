# Avaliação e roteiro do tela

Objetivo da lib: bonita, simples de usar e rápida. A API se inspira no Textual, o desempenho no Ratatui, o
visual no Bubble Tea e no Lip Gloss; `terma` e OpenTUI servem de referência de widgets.

## Onde estamos

- Núcleo Elm: `Model`, `Update` com decoradores, efeitos (`toast`, `confirm`, `choose`, `prompt`, `palette`,
  `alert`, `pick_theme`, `copy`) e assinaturas (`every`).
- Todo widget é uma classe; `Component` com `build()` para criar os próprios.
- 3,2 ms por frame no bench (160x50, tabela de 5 mil linhas), cerca de 300 fps.
- 90 testes; demo com 22 páginas, uma por arquivo; exemplos: todo, contador, pomodoro, explorador, monitor, chat.

## Dívidas pequenas (limpeza)

1. Cinco widgets sobrescrevem `render()` em vez de `_render()` (`ListView`, `Tree`, `Select`, `Collapsible`,
   `Input`) para registrar alvos de clique por item. Falta um gancho único para isso.
2. Duas funções passam de 50 linhas: `KeyParser.feed` e `markdown._blocks`.
3. API duplicada: `Keymap` (o `Update` substitui), `edit`/`edit_area` (o `Field` substitui) e `tick` (o `every`
   substitui na maioria dos casos). O chat ainda guarda `draft` e `cursor` soltos em vez de um `Field`.
4. Sem configuração de lint e tipos no `pyproject.toml`, sem CI e sem medida de cobertura.
5. O driver do Windows nunca rodou num Windows de verdade.

## API: o que mais simplifica o uso

1. **Foco automático.** Hoje cada tela escreve o próprio `tab`/`shift+tab` com `FocusRing`. Widgets focáveis com
   ordem de tabulação resolvida pelo App tirariam o maior bloco de código repetido dos formulários.
2. **Protocolo único de estado.** `Field`, `Selection`, `Suggest` e `TagsState` já têm `handle(key)` e
   `handles(key)`. Falta formalizar (`Protocol`) e deixar o `Update` rotear sozinho:
   `update.bind("nome")` no lugar de um handler por campo.
3. **Sub-modelos.** O shell do demo repassa mensagens para a página aberta na mão (`to_page`). Um
   `update.mount(get, set, sub_update)` faria isso em uma linha e serviria para qualquer app com várias telas.
4. **Dados assíncronos.** Um `Resource` com os estados carregando, pronto e erro, para o padrão de buscar dados
   com um cmd.
5. **Variantes de estilo.** `variant="primary"` existe só no `Button`. Estender para `Panel`, `Text`, `Tags` e
   `Progress`, com tokens de espaçamento.

## Visual

1. Sombra sob modais e dropdowns (o `terma` tem `float_shadow`).
2. Mais temas: rose-pine, dracula, kanagawa, everforest, solarized.
3. Respeitar `NO_COLOR` e cair para 256 ou 16 cores quando o terminal não tem truecolor.
4. Cursor de verdade do terminal nos campos de texto (hoje é uma célula invertida), com piscar opcional.
5. Painel sem foco mais apagado, e transição animada de foco.
6. Links clicáveis (OSC 8) em `Markdown` e `Text`.

## Widgets que faltam

| Origem | Widget |
|---|---|
| terma | `SplitPane` redimensionável, `Tooltip`, `Menu` de contexto, `FilePicker`, modo "jump" |
| terma, Bubble Tea | desfazer/refazer, seleção e busca no `TextArea` |
| awesome-textualize | `DatePicker`, `ColorPicker`, `Countdown`/`Stopwatch`, QR code, imagem (kitty, sixel, meio-bloco) |
| Posting | abas que fecham, editor de pares chave-valor |
| Ratatui | `Gauge`, `Canvas` com formas, mapa de calor |
| Bubble Tea | `RadioGroup`, lista de múltipla seleção, assistente em passos |

## Desempenho

1. Não redesenhar quando o model não mudou (hoje toda mensagem gera um frame).
2. Cache de quebra de linha do `Text` por (texto, largura).
3. `Viewport` desenha o filho inteiro a cada frame; falta desenhar só a janela visível.
4. Guardar a árvore entre frames e medir só o que mudou (o `terma` chama de `retained_renderer`).
5. Depois disso, o núcleo em Rust (buffer, diff, layout) sem mudar a API.

## Terminal

1. Modo inline (sem tela alternativa), para ferramentas de linha de comando.
2. Protocolo de teclado do kitty, para combinações como `ctrl+shift+p` e `ctrl+enter`.
3. Suspender com `ctrl+z` e eventos de foco da janela.

## Próximos passos sugeridos

1. Foco automático, protocolo de estado e sub-modelos (API 1 a 3).
2. Passada visual: sombras, temas, queda de cores e cursor real.
3. `SplitPane`, `Menu`, `Tooltip`, `FilePicker`, `DatePicker` e desfazer no `TextArea`.
