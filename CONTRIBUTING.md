# Contribuindo com o tela

O tela é Python puro (3.10+) e não tem dependências em tempo de execução. As ferramentas de desenvolvimento ficam
no grupo `dev` do `pyproject.toml` e rodam com o [uv](https://docs.astral.sh/uv/).

## Preparar o ambiente

```bash
uv sync --group dev                 # pytest e pytest-cov
uv sync --group dev --group chat    # também as dependências do exemplo de chat (Python 3.11+)
```

## Comandos do dia a dia

```bash
uv run --group dev pytest -q                                  # testes (o de chat é pulado sem o grupo chat)
uv run --group dev --group chat pytest -q                     # todos os testes, inclusive o chat
uvx ruff check                                                # lint (regras em [tool.ruff])
uvx ruff format --diff                                        # mostra o que o formatador mudaria
uvx ty check                                                  # checagem de tipos (configuração em [tool.ty])
uv run --group dev pytest -q --cov --cov-report=term-missing  # cobertura de tela/ (sem tela/demo)
uv run python bench.py                                        # custo por frame: tabela e formulário
uv run python bench.py --json                                 # o mesmo bench em JSON, para comparar
```

Snapshots de tela ficam em `tests/snapshots/`. Para regravar depois de uma mudança visual proposital:

```bash
TELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q
```

A CI (`.github/workflows/ci.yml`) roda o lint, os testes no Linux (3.10, 3.12 e 3.13), no Windows e no macOS
(3.12) e os testes do chat num job à parte (3.12).

## Convenções

- **Widgets são classes.** `Text`, `Panel`, `Input`... Para compor os seus, herde de `Component` e escreva
  `build()`. Funções minúsculas (`row`, `col`, `center`) são só atalhos de layout.
- **Nomes de função em minúsculas** (`snake_case`); classes em `PascalCase`; constantes em `MAIUSCULAS`.
- **Imports no topo do módulo**, nunca dentro de função. Imports de uma plataforma só ficam sob o guarda
  `if os.name == "nt":` (veja `tela/core/terminal.py`).
- **`__all__` só em `tela/__init__.py`**: é a API pública. Os outros módulos não declaram `__all__`.
- **Models imutáveis**: o estado herda de `Model` (dataclass congelada) e muda com `.set()`, que devolve uma
  cópia. Nada de alterar listas ou atributos no lugar; use tuplas e as ajudas de `tela.core.state`.
- **Funções com menos de 50 linhas.** Passou disso, quebre em funções menores com nomes que digam o que fazem.
- **Constantes com nome** para limites, tempos e tamanhos, em vez de números soltos no meio do código.
- **Docstrings, comentários e textos de interface em português.**
- **Sem dependências em tempo de execução.** Ferramentas de desenvolvimento entram nos grupos de
  `[dependency-groups]`.
- **Sem código legado ou de compatibilidade.** Quando uma API é trocada, a antiga sai no mesmo commit, junto com
  os usos dela.
- **Linhas de até 120 colunas.** O `ruff check` aponta o que passar.
- **Commits no formato convencional**: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `ci:`,
  `perf:`.

Todo recurso novo vem com teste. Para apps inteiros, use `tela.testing` (`press`, `Tester`, `assert_snapshot`):
os testes rodam sem terminal.

## Como o demo é organizado

O demo (`uv run tela`) é uma galeria: cada recurso tem um exemplo vivo e o código ao lado.

```
tela/demo/
  app.py        o shell: menu lateral, busca, paleta e repasse de mensagens para a página aberta
  page.py       o contrato de uma página: Page, Ctx e os grupos do menu
  pages/        uma página por arquivo
    __init__.py a ordem do menu (PAGES)
```

Cada arquivo em `tela/demo/pages/` exporta um `PAGE` com nome, grupo, descrição, estado inicial, `Update` próprio,
view e o código de exemplo. Para criar uma página:

1. Crie `tela/demo/pages/<nome>.py` copiando uma página parecida (por exemplo `form.py`).
2. Importe o módulo em `tela/demo/pages/__init__.py` e coloque o `PAGE` dele no grupo certo de `PAGES`.
3. Rode `uv run tela` e confira a página, e `uv run --group dev pytest -q` para os testes do demo.
