"""A modal (Vim-like) editor: buffers, a file tree, a fuzzy finder, project search and safe saving.

    uv run python -m examples.editor [file]

  files.py     disk work in background jobs: index, read, atomic write, search
  model.py     the model: buffers, tree, search results, view options
  commands.py  callbacks: open, save, close, quit, search, jump, undo history, ex commands
  keys.py      the shortcuts (`update`)
  view.py      the screen

The editor writes only to the file it opened or to a path typed with `:w <path>`; writing over another existing
file asks first, and a write goes to a temporary file that then replaces the target, so a crash never leaves half a
file. Quitting with unsaved changes offers to save them.
"""
