"""File explorer: tree, preview (images, Markdown, code, hex), search, fuzzy finder, bookmarks and file changes.

    uv run python examples/explorer [folder]

  files.py     listing, scanning, folder sizes and the create/rename/delete that never leave the opened folder
  preview.py   PNG/GIF/PPM images (terminal pixels or half blocks), JPEG/BMP sizes, Markdown, code, hex dumps
  state.py     the model and the tree (folders load when they open; sorted; hidden entries on or off)
  update.py    the keys and the callbacks
  view.py      tree on the left; path, file info and the preview on the right

Shows: a TreeState whose folders load on demand, a search across closed folders, a fuzzy finder over an index built
in a background job (`work`), previews (file reads, image decoding) and folder sizes built in jobs, prompt and
confirm dialogs (every destructive action asks first), find over the bookmarks, clickable Breadcrumbs and copying the
path. Every key in the footer is a button.
"""
