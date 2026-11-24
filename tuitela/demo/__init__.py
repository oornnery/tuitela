"""The tuitela demo: a gallery with every library feature, a live example and its code.

    uv run tuitela

  app.py     the shell: sidebar, search, palette and message routing
  page.py    the page contract (state, Update, view, code)
  pages/     one page per file, grouped in the menu
"""

from .app import Demo, main, subscriptions, update, view
from .pages import PAGES

__all__ = ["PAGES", "Demo", "main", "subscriptions", "update", "view"]
