"""Demo do tela: uma galeria com cada recurso da lib, um exemplo vivo e o código.

    uv run tela

  app.py     o shell: menu lateral, busca, paleta e repasse de mensagens
  page.py    o contrato de uma página (estado, Update, view, código)
  pages/     uma página por arquivo, agrupadas no menu
"""

from .app import Demo, main, subscriptions, update, view
from .pages import PAGES

__all__ = ["PAGES", "Demo", "main", "subscriptions", "update", "view"]
