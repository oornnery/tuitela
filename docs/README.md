# Gallery

Every image here is drawn by tuitela itself: `scripts/shots.py` runs the examples and the demo headless, drives them
with keys, typing and clicks, and saves the still shots as SVG and the animations as GIF.

[Back to the README](../README.md) · [Português (Brasil)](../README.pt-BR.md)

## Animations

**The banner**: the `Logo` widget drawing the name over rain, as the chat example opens.

![Banner](images/banner.gif)

**The demo**: moving through the pages, typing in a form, opening the command finder and a confirm dialog.

![The demo](images/demo.gif)

**Todo**: adding a task, checking it, and clearing the done ones through the confirm dialog.

![Todo](images/todo-demo.gif)

**Editor**: a change, the file tree, and a substitution.

![Editor](images/editor-demo.gif)

## Examples

| | |
|---|---|
| **Counter** ![Counter](images/counter.svg) | **Todo** ![Todo](images/todo.svg) |
| **Monitor** ![Monitor](images/monitor.svg) | **Explorer** ![Explorer](images/explorer.svg) |
| **Editor** ![Editor](images/editor.svg) | **Chat** ![Chat](images/chat.svg) |
| **Stress** ![Stress](images/stress.svg) | |

## Demo pages

| | |
|---|---|
| **Text and styles** ![Text and styles](images/demo-text.svg) | **Layout** ![Layout](images/demo-layout.svg) |
| **Form** ![Form](images/demo-form.svg) | **Table** ![Table](images/demo-table.svg) |
| **Charts** ![Charts](images/demo-charts.svg) | **Graphics** ![Graphics](images/demo-graphics.svg) |
| **Dashboard** ![Dashboard](images/demo-dashboard.svg) | **A dialog over a page** ![Dialog](images/demo-dialog.svg) |

## Making the images again

`uv run --group chat --group docs python scripts/shots.py` redraws every image in `images/` (it needs `rsvg-convert` from librsvg for the GIFs; without the chat group, the chat image
is skipped). The clock is frozen and the data is made up, so the images are the same on every run, except the
stress example's frame meter, which shows real timings.

`uv run python scripts/check_readme.py` runs every Python block of `README.md` and `README.pt-BR.md` and fails if one
breaks.
