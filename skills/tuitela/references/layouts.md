# Whole screens

Arrangements for a whole app, ready to copy. Each function takes the model and the parts of your screen, and says
what a narrow terminal shows: there, panes side by side become one pane at a time. The demo has them live
(`uv run tuitela`, page Layouts).

| The app | Layout |
|---|---|
| a few places, one page each: mail, settings | [sidebar](#sidebar) |
| a list and the marked item: messages, files, tickets | [list and detail](#list-and-detail) |
| panes the user resizes: editors, database clients | [workbench](#workbench) |
| numbers first, charts below: monitors, reports | [dashboard](#dashboard) |
| the newest at the bottom and a field: chats, agents, consoles | [chat](#chat) |
| columns of equal weight: tasks by state | [board](#board) |
| one question at a time, or only a text: installers, notes | [one column](#one-column) |

## One pane at a time

What the narrow side of `Fit` shows. `m.pane` is an `int` field of the model.

```python
from tuitela import Center, Col, Dock, Fit, Footer, Grid, Header, Input, Row, SplitPane, Tabs, Viewport

SIDE_BY_SIDE = 90  # columns from which the panes fit side by side


def show(m, i):
    return m.set(pane=i)


def one_at_a_time(m, **panes):
    i = min(m.pane, len(panes) - 1)
    return Tabs(tuple(panes), i, on_change=show, body=tuple(panes.values())[i], key="panes", grow=1)
```

## Sidebar

```python
def sidebar(m, places, page):
    wide = Dock(page, left=Col(places, width=24), gap=(0, 1))
    return Dock(Fit({0: one_at_a_time(m, page=page, places=places), SIDE_BY_SIDE: wide}),
                top=Header("app"), bottom=Footer())
```

## List and detail

```python
def list_and_detail(m, items, detail):
    wide = Row(Col(items, grow=1), Col(detail, grow=2), gap=1)
    return Dock(Fit({0: one_at_a_time(m, list=items, open=detail), SIDE_BY_SIDE: wide}), bottom=Footer())
```

## Workbench

`SplitPane` keeps the place of its divider; two of them need a `key=` each.

```python
def workbench(m, files, editor, terminal):
    rows = SplitPane(editor, terminal, vertical=True, ratio=0.7, key="rows")
    wide = SplitPane(files, rows, ratio=0.25, maximum=0.4, key="columns")
    narrow = one_at_a_time(m, files=files, editor=editor, terminal=terminal)
    return Dock(Fit({0: narrow, SIDE_BY_SIDE: wide}), bottom=Footer())
```

## Dashboard

No `Fit`: the grid stacks the charts by itself. The `Viewport` scrolls when they are taller than the screen.

```python
def dashboard(m, tiles, charts):
    body = Col(Grid(*tiles, columns=len(tiles), gap=1), Grid(*charts, min_cell=36, gap=1))
    return Dock(Viewport(body, focusable=True), top=Header("app"), bottom=Footer())
```

## Chat

`anchor="bottom"` follows what arrives, unless the user scrolled up. The context leaves first when there is no room.

```python
def chat(m, messages, context):
    talk = Dock(Viewport(messages, anchor="bottom", focusable=True), bottom=Input(m.draft, look="box"))
    wide = Row(Col(talk, grow=1), Col(context, width=30), gap=1)
    return Dock(Fit({0: talk, SIDE_BY_SIDE: wide}), top=Header("app"), bottom=Footer())
```

## Board

```python
def board(m, **columns):
    wide = Row(*(Col(column, grow=1) for column in columns.values()), gap=1)
    return Dock(Fit({0: one_at_a_time(m, **columns), SIDE_BY_SIDE: wide}), bottom=Footer())
```

## One column

A form, a step (a `Stepper` above it) or a text in the middle, no wider than a line that reads well.

```python
def one_column(m, content):
    return Dock(Center(Col(content, max_width=72)), bottom=Footer())
```
