# Data

The Data pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code behind it.

[Back to the gallery](README.md) · [Basics](basics.md) · [Input](input.md) · **Data** · [Visual](visual.md) · [App](app.md)

## Lists

Lists: List with a custom render and search; a Tree that opens and closes.

![Lists](images/pages/data-lists.gif)

```python
List(fruits, render=fruit_text, on_select=pick)   # the App keeps mark and scroll
Tree(roots, on_select=pick_file)    # → ← open and close; enter on a leaf picks it
def pick(m, fruit): ...       # ↑/↓ j/k home/end pgup/pgdn and the wheel: no code
```

Names in the sample: `List`, `Tree`.

The whole page: [tuitela/demo/pages/data/lists.py](../tuitela/demo/pages/data/lists.py).

## Table

Table: a TableState with stripes, the marked row, sorting by column, cell editing and search.

![Table](images/pages/data-table.gif)

```python
rows: TableState = TableState(("name", "year"), ROWS)      # in the model
Table(m.rows, editable=True, zebra=True, on_select=show, on_sort=sorted_by,
      on_edit=save_cell)        # save_cell(m, (row, column, text))
m.rows.current    m.rows.sort_by(1)    m.rows.with_rows(new_rows)
```

Names in the sample: `Table`, `TableState`.

The whole page: [tuitela/demo/pages/data/table.py](../tuitela/demo/pages/data/table.py).

## Tabs

Tabs: Tabs with content per tab and a Paginator to switch pages inside a tab.

![Tabs](images/pages/data-tabs.gif)

```python
Tabs(("Summary", "Numbers", "Notes"), m.tab, on_change=set_tab)   # set_tab(m, index)
Paginator(m.page, total, on_change=set_page)     # ●○○; kind="numbers": 2/5
```

Names in the sample: `Paginator`, `Tabs`.

The whole page: [tuitela/demo/pages/data/tabs.py](../tuitela/demo/pages/data/tabs.py).

## Files

Files: a lazy Tree of the real folder (`file_roots`) and a preview with Code/Markdown.

![Files](images/pages/data-files.gif)

```python
tree: TreeState = TreeState(file_roots(Path(".")))   # folders load when they open
Tree(m.tree, on_select=open_file)       # → ← open and close, enter on a file picks it
m.tree.current.data                     # the marked Path
Viewport(Code(text, language="python", line_numbers=True))   # scrolls by itself
```

Names in the sample: `Code`, `file_roots`, `Tree`, `TreeState`, `Viewport`.

The whole page: [tuitela/demo/pages/data/files.py](../tuitela/demo/pages/data/files.py).

## Finder

Finder: fuzzy search over a few thousand fake file paths, with matched letters and a preview. f2 switches to
the boxed look: the list in a box with the query over a rule, the preview in the box beside it.

![Finder](images/pages/data-finder.gif)

```python
files: FinderState = FinderState(paths)     # str or (text, value) items
Finder(m.files, preview=show, on_pick=open_file)   # open_file(m, value)
Finder(m.files, preview=show, boxed=True)   # the list in a box, the preview beside
# typing, arrows, clicks and the wheel need no code   (or: find(paths, on_pick=...))
```

Names in the sample: `Finder`, `FinderState`.

The whole page: [tuitela/demo/pages/data/finder.py](../tuitela/demo/pages/data/finder.py).

## JSON

JSON: a tree with colored keys and values that opens and closes; and copy to the clipboard.

![JSON](images/pages/data-json.gif)

```python
json: TreeState = TreeState(json_tree(data))   # or plain Tree(json_tree(data))
Tree(m.json, on_select=show)         m.json.current.key    # "$.users[0].name"
return m, copy(text)                 # clipboard (OSC 52)
Shimmer("loading…")                  # a light that runs over the text
```

Names in the sample: `copy`, `json_tree`, `Shimmer`, `Tree`, `TreeState`.

The whole page: [tuitela/demo/pages/data/jsonview.py](../tuitela/demo/pages/data/jsonview.py).

## Markdown

Markdown with colored code, inside a scrolling Viewport.

![Markdown](images/pages/data-markdown.gif)

```python
Viewport(Markdown(text))    # scrolls by itself: wheel, pgup/pgdn, home/end
Markdown("see the [docs](https://example.com)")           # clickable link (OSC 8)
Markdown(text, copy=True)                       # a copy button on every code block
```

Names in the sample: `Markdown`, `Viewport`.

The whole page: [tuitela/demo/pages/data/markdown.py](../tuitela/demo/pages/data/markdown.py).

## Code

Code: a read-only block highlighted by language, with line numbers that start anywhere, marked lines and a copy
button; and Diff with as many lines of context around each change as asked.

![Code](images/pages/data-code.gif)

```python
Code(source, "python", start=40, highlight_lines={41}, copy=True)   # ⧉ copies it
Code(text, "json", line_numbers=False)      Code(text, "toml")      # None: plain text
Diff(old, new)                      # three lines around each change
Diff(old, new, context=0)           # only the changed lines
```

Names in the sample: `Code`, `Diff`.

The whole page: [tuitela/demo/pages/data/code.py](../tuitela/demo/pages/data/code.py).

## Log view

Log view: a LogState written by a timer; levels filter the view, scrolling up stops following the end.

![Log view](images/pages/data-log-view.gif)

```python
log: LogState = LogState(max_lines=500)               # in the model
m.set(log=m.log.write("disk almost full", level="warning"))
Log(m.log, timestamps=True, levels={"warning", "error"})   # ↑/↓ scroll, end follows
@update.every(0.5, when="running")                    # a timer that writes lines
```

Names in the sample: `Log`, `LogState`.

The whole page: [tuitela/demo/pages/data/logs.py](../tuitela/demo/pages/data/logs.py).

## Collapsible

Collapsible: sections that open and close, kept by the App, in the model, or as a bool with a callback.

![Collapsible](images/pages/data-collapsible.gif)

```python
Collapsible("Details", body, summary="1 line")    # the App keeps whether it is open
Collapsible("Sales", chart, open=m.details)           # CollapsibleState in the model
Collapsible("Advanced", body, open=m.advanced, on_toggle=set_open)   # (m, is_open)
```

Names in the sample: `Collapsible`.

The whole page: [tuitela/demo/pages/data/collapsible.py](../tuitela/demo/pages/data/collapsible.py).

## Data extras

Data extras: the mark and the selected look of a List and of a Table, a Table with no rows, a Tree that tells what
opened and where the mark went, Tabs and a Menu that are only drawn, and a Finder with its preview below the list.

![Data extras](images/pages/data-data-extras.gif)

```python
List(m.picks, multi=True, marker="▸", selected_style=SELECTED, on_change=chosen)
Table(m.rows, header_style="bold $secondary", selected_style=SELECTED, gap=4)
Table((), columns=("name", "kind"), empty="no rows yet")    Tree((), empty="no files")
Tree(roots, on_toggle=opened, on_move=marked)    # opened(m, node)    marked(m, node)
Tabs(labels, 1, closable=True)    Menu(items, 1, horizontal=True)        # drawn only
Finder(m.cmds, preview=about, side=False, placeholder="command…", title="about")
```

Names in the sample: `Finder`, `List`, `Menu`, `Table`, `Tabs`, `Tree`.

The whole page: [tuitela/demo/pages/data/extras.py](../tuitela/demo/pages/data/extras.py).
