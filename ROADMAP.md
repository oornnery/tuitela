# Roteiro do tela

Objetivo da lib: bonita, simples de usar e rápida. A API se inspira no Textual, o desempenho no Ratatui, o
visual no Bubble Tea e no Lip Gloss; `terma`, OpenTUI e os widgets da lista awesome-textualize servem de
referência do que trazer.

Regras ao trazer algo de fora: usar o vocabulário da própria lib (não copiar nomes) e, quando já existe um
widget parecido, estender com uma opção em vez de criar outro.

## Feito

- **Núcleo:** `Model`, `Update` com decoradores (`on`, `key`, `bind`, `mount`, `focus`), efeitos e diálogos
  (`toast`, `confirm`, `choose`, `prompt`, `palette`, `alert`, `menu`, `copy`, `pick_theme`, `pick_file`,
  `pick_date`, `pick_color`), assinaturas (`every`), `Resource` para dados assíncronos.
- **Estado pronto:** `Field` (desfazer, seleção, palavra, busca), `Selection`, `Suggest`, `TagsState`,
  `DateState`, `Focus`, `Drag`.
- **Widgets:** todos são classes; `Component` para criar os próprios. Layout, formulário, navegação,
  indicadores, painéis (`SplitPane`, `Tooltip`, `Menu`), escolhas, tempo, gráficos (`Canvas`, `Image`,
  `QRCode`, `Plot`), diagramas em texto (`Diagram`: fluxograma e sequência) e grafos (`Graph`, `GraphView`).
- **Visual:** 13 temas com contraste testado, sombras, queda para 256/16 cores e `NO_COLOR`, links (OSC 8),
  borda padrão configurável.
- **Entrada:** mouse com soltar e arrastar, colagem em bloco, arquivo solto no terminal, área de transferência.
- **Organização:** `tela/core` (app, update, efeitos, estado, terminal), `tela/render` (buffer, nós, estilo, tema),
  `tela/layout` (`box`, `stack`, `overlay`, `viewport`, `panes`), `tela/widgets`, `tela/graphics`, `tela/demo` (uma
  página por arquivo). Tudo que é público se importa de `tela`. Testes agrupados pelas mesmas pastas.
- **Ferramentas:** lint limpo, CI (Linux, macOS, Windows), cobertura em 86%, pacote instalável com o demo,
  `Tester` e snapshots, exportação SVG, recarga a quente, bench com dois cenários.

## Próximos passos, do mais simples e útil ao mais complexo

### 1. Pendências pequenas

- `Diagram`: rótulo no formato `A -- texto --> B`, blocos `loop`/`alt`, rolagem horizontal para grafos largos.
- Formato da célula: hoje tem 3 itens, ou 4 quando há link. Padronizar.
- Cinco widgets sobrescrevem `render()` em vez de `_render()`; falta um gancho único para alvos por item.
- 96 erros do verificador de tipos (`ty`); depois de zerar, ligar no CI.
- Arquivo `LICENSE` (o projeto declara MIT só nos metadados).

### 2. Opções em widgets que já existem

- `pick_file(save=True)`: salvar com nome e confirmação antes de sobrescrever.
- `Menu(horizontal=True)` com itens aninhados: barra de menus com submenus.
- `Table`: aceitar registros e CSV, alinhamento por coluna, arrastar para reordenar linhas.
- `Tree`: provedor de filhos plugável (pastas remotas, dados sob demanda).
- `Overlay`: entrada com animação (barra lateral que desliza).
- `Wrap`: filhos que quebram em linhas; `Padding` e `Align` como atalhos do `Box`.
- `Form` declarativo: campos, validação e envio em cima de `Focus` e `Field`.
- `pick_color`: editar e gerar paleta.
- `AstView`: árvore de sintaxe de um código Python, em cima do `Tree`.

### 3. Desempenho

- Não redesenhar quando o model não mudou.
- Cache de quebra de linha do `Text` por (texto, largura).
- `Viewport` desenhar só a janela visível.
- Guardar a árvore entre frames e medir só o que mudou.

### 4. Terminal

- Cursor real do terminal nos campos de texto.
- Imagem pelo protocolo do kitty (a sequência já é gerada; falta o gancho no núcleo).
- Modo inline (sem tela alternativa), suspender com `ctrl+z`, eventos de foco da janela.
- Protocolo de teclado do kitty, para `ctrl+shift+letra`, `ctrl+enter` e `ctrl+backspace` de verdade.
- Rodar o driver do Windows num Windows real.

### 5. Itens complexos (por último)

- Buscador no estilo fzf, com prévia, integrado ao exemplo do explorador.
- Efeitos visuais: neve, chuva de caracteres, fogos, texto que se revela.
- Editor de nós: caixas arrastáveis e ligações criadas arrastando de uma porta a outra.
- Editor modal de exemplo (modos normal, inserção e visual, movimentos e operadores) com módulo de apoio.
- Terminal embutido básico (só Linux e macOS) como exemplo, com módulo de integração.
- Multiplexador de exemplo, em cima do terminal embutido e do `SplitPane`.
- Núcleo em Rust (buffer, diff, layout) sem mudar a API.

## Fora do escopo

PDF e vídeo (precisam de decodificadores grandes), widgets que dependem de serviços externos, e classes
utilitárias no estilo Tailwind (o estilo em texto já cobre).
