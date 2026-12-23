# tuitela

![tuitela](docs/images/banner.gif)

[![lint](https://github.com/oornnery/tuitela/actions/workflows/lint.yml/badge.svg)](https://github.com/oornnery/tuitela/actions/workflows/lint.yml)
[![test](https://github.com/oornnery/tuitela/actions/workflows/test.yml/badge.svg)](https://github.com/oornnery/tuitela/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/tuitela.svg)](https://pypi.org/project/tuitela/)
[![Python](https://img.shields.io/pypi/pyversions/tuitela.svg)](https://pypi.org/project/tuitela/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

English · [Português (Brasil)](README.pt-BR.md)

Terminal UIs in pure Python. Your app is one immutable model, an `update` that turns messages into a new
model, and a `view` that draws the model as a tree of widgets. Python 3.10+, no dependencies, Linux, macOS and
Windows 10+.

![The demo: moving through the pages and opening a dialog](docs/images/demo.gif)

## The idea

- **The state is one value.** A `Model` is a frozen dataclass. `.set(...)` returns a changed copy; nothing
  changes in place, so every frame is drawn from a value you can print, compare and test.
- **`update` and `view` are plain functions.** A key, a click, a timer or a finished job becomes a message;
  `update` returns the next model (and maybe an effect, like opening a dialog); `view` draws it.
- **Widgets wire themselves.** `Input(m.draft)` receives its state straight from the model. The App finds where
  that state lives, sends it the keys and writes the new state back. There is no binding code.
- **One way to do each thing.** A callback is a named function. A per-item action passes `value=`. A condition
  is a field or property name. A dialog is an effect that calls you back.

It is good at the things a terminal app needs every day: forms, lists and tables that stay fast with 100,000
rows, dialogs that stack, background jobs that report progress, mouse and themes out of the box, and a test
driver that runs the whole app without a terminal. Only the cells that changed reach the terminal.

## Install

```bash
pip install tuitela
# or
uv add tuitela
```

Try the demo without installing anything (Linux, macOS and Windows):

```bash
uvx tuitela
```

From source:

```bash
git clone https://github.com/oornnery/tuitela
cd tuitela
uv sync              # or: pip install .
uv run tuitela       # the demo
```

If an AI coding agent writes your app, give it the [tuitela skill](skills/tuitela/SKILL.md): which widget, layout or
effect to use for each case, the patterns the library expects and the mistakes to avoid.

```bash
npx skills add oornnery/tuitela
```

## A first app

`examples/counter.py`:

```python
"""Counter: the smallest tuitela app. + and - (or the buttons) change the value; ctrl+t themes; q quits."""

from tuitela import App, Button, Center, Col, Footer, Model, Panel, Row, markup


class Counter(Model):
    count: int = 0


def inc(m: Counter) -> Counter:
    """add"""
    return m.set(count=m.count + 1)


def dec(m: Counter) -> Counter:
    """subtract"""
    return m.set(count=m.count - 1)


def view(m: Counter):
    color = "$success" if m.count >= 0 else "$error"
    with Center(grow=1), Panel(title="Counter", padding=(1, 3)), Col(gap=1):
        yield markup(f"value: [bold {color}]{m.count}[/]")
        with Row(gap=2):
            yield Button("−", on_click=dec)
            yield Button("+", on_click=inc, variant="primary")
    yield Footer()


if __name__ == "__main__":
    final = App(Counter(), {"+": inc, "-": dec}, view).run()
    print(f"ended at {final.count}")
```

![The counter](docs/images/counter.svg)

The view yields its nodes from top to bottom, and `with` puts what is yielded in its block inside a container
(here a column, in a panel, in the center). `+` and `-` call `inc` and `dec`. Tab moves between the two buttons;
enter, space or a click presses one. `Footer()` lists the keys, and each label is the first line of the function's
docstring. `q` quits, `ctrl+t` opens the theme picker, and `run()` returns the final model.

## How it works

### The loop

Everything that happens becomes a message. `update` turns the message and the current model into the next
model. `view` draws that model; the App compares the new frame with the last one and writes only the cells that
changed.

```mermaid
flowchart LR
    events["key, click, paste, resize,<br/>timer, job result"] -->|message| update
    update -->|next model| model[("model")]
    update -.->|"effect: dialog, job, toast, focus"| app["App"]
    app -.->|"callback with the answer"| update
    model --> view
    view -->|widget tree| diff["render + diff"]
    diff -->|changed cells| terminal
```

### Where a key goes

A key goes to the first place that takes it.

```mermaid
flowchart TD
    key["key"] --> appkeys{"an App key?<br/>(ctrl+t)"}
    appkeys -->|yes| picker["theme picker"]
    appkeys -->|no| screen["the screen on top<br/>(a dialog is a screen)"]
    screen --> widget{"focused widget<br/>takes it?"}
    widget -->|yes| callback["widget state changes,<br/>its callback runs"]
    widget -->|no| tab{"tab or shift+tab?"}
    tab -->|yes| focus["focus moves"]
    tab -->|no| update{"update: an active<br/>@update.key or handler?"}
    update -->|yes| handler["your function"]
    update -->|no| quit["q or ctrl+c quit;<br/>esc closes a dialog"]
```

An open dropdown takes every key until it closes. A paste goes to the focused widget; the wheel goes to the
widget under the pointer.

### The modules

Your code imports names from `tuitela`. Each name loads its module on first use, so `import tuitela` is cheap.

```mermaid
flowchart TB
    app["your app: from tuitela import ..."] --> api["tuitela (the public API)"]
    api --> core["core<br/>App, Model, Update, effects,<br/>workers, keys, focus routing, pilot"]
    api --> render["render<br/>Node, Text, Style, themes,<br/>buffer and diff, markup, animation, SVG"]
    api --> layout["layout<br/>Row, Col, Grid, Dock, Fit, Box, Panel,<br/>Viewport, SplitPane, Modal, Scope"]
    api --> widgets["widgets<br/>input, data, feedback, frame,<br/>dialogs, effects, editor, terminal"]
    api --> graphics["graphics<br/>Canvas, Plot, Image, QRCode,<br/>diagrams, node editor"]
```

## Concepts

The snippets below run in order: a later one can use what an earlier one defined.

### Model and `.set`

```python
from tuitela import Field, ListState, Model


class Task(Model):
    title: str
    done: bool = False


class Tasks(Model):
    tasks: ListState = ListState((Task("learn tuitela"), Task("write an app", done=True)))
    draft: Field = Field()

    @property
    def done(self) -> int:
        return sum(t.done for t in self.tasks.items)


before = Tasks()
after = before.set(draft=Field("buy milk"))
assert before.draft.value == "" and after.draft.value == "buy milk"  # `before` did not change
assert after.done == 1
```

Use tuples, never lists. Widget states (`Field`, `ListState`, `TableState`, `SelectState`...) are models too.
`set_at`, `insert_at`, `remove_at`, `move` and `clamp` help with tuples.

### `update`, keys and handlers

An App takes a model, an update and a view. The update can be an `Update`, a dict of shortcuts, or nothing
when the widgets' callbacks do all the work:

```python
from tuitela import App, Col, Footer, Input, Model, Panel, Resize, Text, Update, fx


class Note(Model):
    text: Field = Field()
    saved: str = ""
    width: int = 0

    @property
    def dirty(self) -> bool:
        return self.text.value != self.saved


notes = Update()


@notes.key("ctrl+s", help="save", when="dirty")
def save(m: Note):
    return m.set(saved=m.text.value), fx.toast("saved", "success")


@notes.on(Resize)
def resized(m: Note, msg: Resize) -> Note:
    return m.set(width=msg.width)


def note_view(m: Note):
    title = "note *" if m.dirty else "note"
    return Col(Panel(Input(m.text, placeholder="write something"), title=title), Text(f"{m.width} columns"),
               Footer())


App(Note(), notes, note_view).run()
App(Counter(), {"+": inc, "-": dec}, view).run()  # a dict of shortcuts
```

- `@update.key(*keys, help=..., when=..., unless=...)` is a shortcut. `help` is its label in `Footer()`; keys
  that share a `help` show as one entry (`+/- zoom`). The focused widget takes its keys first (a text field uses
  ctrl+w to delete a word); `keep=True` gives the key to the shortcut instead:
  `@update.key("ctrl+w", help="close tab", keep=True)`.
- `@update.on(MsgType, attr=pattern, when=..., unless=...)` takes any message. `@update.on(Click, target="reset")`
  runs when the node drawn with `id="reset"` is clicked.
- `@update.every(seconds, when=...)` is a timer (see [Timers](#timers)).
- `update.fallback(fn)` gets what nothing else took.
- `when=` and `unless=` name a field or property of the model. A complex condition becomes a named
  `@property`. A shortcut that is not active also leaves the footer.

A handler takes `(model)` or `(model, msg)` and returns the next model or `(model, cmd)`. The first handler
that matches wins; one that returns `None` passes the message on. A cmd is an effect, a plain function (runs in
a thread), an async function, an async generator (each `yield` becomes a message) or a list of these.

### `view` and layout

`view(model)` returns a tree of nodes. Layout is a few containers:

```python
from tuitela import Box, Col, Dock, Fit, Grid, Header, Panel, Row, Span, Text, Viewport


def cards():
    return Grid(Span(Panel("over two columns", title="span"), cols=2), Panel("a"), Panel("b"), Panel("c"),
                Panel("d"), columns="1fr 1fr 16")


def lines():
    return Viewport(Col(*(Text(f"line {i}") for i in range(200))), grow=1)  # scrolls with the wheel


def layout_view(m: Note):
    narrow = Col(cards(), lines(), grow=1)
    wide = Row(Box(cards(), padding=(1, 2), width="40%"), lines(), gap=1, grow=1)
    return Dock(Fit({0: narrow, 100: wide}), top=Header("layout", "a demo"), bottom=Footer())


App(Note(), layout_view).run()
```

- `Row(...)` and `Col(...)` place children side by side or stacked; `grow=` shares the free space, `width=`
  takes cells or a percentage, `gap=` spaces them. A `None` child is left out: `Col(header if m.header else
  None, body)`.
- `Grid(columns="20 1fr 2fr")` sizes columns by count, width and share; `Grid(*cards, min_cell=24)` fits as many
  columns as it can; `Span(child, cols=2)` spans cells.
- `Dock(body, top=, bottom=, left=, right=)` gives the edges their own size and the body the rest.
- `Fit({0: narrow, 80: medium, 120: wide})` draws the child for the width it gets.
- Borders are `"square"` (the default; `set_border` changes it), `"rounded"`, `"double"`, `"heavy"`, `"dashed"`,
  `"dotted"` and `"ascii"`. `Rule("part", align="center")` draws a line with its title in the middle.
- `Row(a, b, c, justify="between")` places the room its children leave free: "start" (the default), "center",
  "end", "between", "around" or "evenly"; `align=` places them on the other axis. `min_height=` and
  `max_height=` limit a height as `min_width=` and `max_width=` limit a width.
- `Box` adds a border, padding, a title on the top border and a subtitle on the bottom one
  (`Panel(rows, title="Files", subtitle="9 of 459")`); `Panel` is a box whose border lights up when the focus is
  inside. `style="on $surface"` fills it with a color.
- `Viewport` scrolls its child and follows the focused widget (and the step marked in a `SequenceView`).
- `SplitPane(menu, page, ratio=0.2, maximum=0.4)` puts a divider between two panes, dragged with the mouse or
  moved with ctrl+←/→; `minimum` and `maximum` say how far it goes.
- `Center`, `Align`, `Spacer`, `Wrap`, `Layers`, `Collapsible` and `Tooltip` cover the rest.

Whole screens ready to copy (sidebar, list and detail, workbench, dashboard, chat, board, one column), each with what
a narrow terminal shows: [skills/tuitela/references/layouts.md](skills/tuitela/references/layouts.md), and live in the
demo, page Layouts.

### Views that yield

A view (and a `Component.build`) can also be a generator. What it yields makes a column, `None` is left out, and a
container opened with `with` takes what is yielded inside its block. These two views draw the same screen:

```python
from tuitela import App, Button, Col, Footer, Header, List, ListState, Model, Panel, Row, Text


class Todos(Model):
    todos: ListState = ListState(("milk", "eggs"))
    note: str = ""


def add(m: Todos) -> Todos:
    return m.set(todos=m.todos.add("bread"), note="added bread")


def clear(m: Todos) -> Todos:
    return m.set(todos=ListState(()), note="")


def call_view(m: Todos):
    return Col(
        Header("todo"),
        Row(Button("Add", on_click=add), Button("Clear", on_click=clear), gap=1),
        Panel(List(m.todos), title="tasks", grow=1),
        Text(m.note, style="$muted") if m.note else None,
        Footer(),
    )


def yield_view(m: Todos):
    yield Header("todo")
    with Row(gap=1):
        yield Button("Add", on_click=add)
        yield Button("Clear", on_click=clear)
    with Panel(title="tasks", grow=1):
        yield List(m.todos)
    if m.note:
        yield Text(m.note, style="$muted")
    yield Footer()


App(Todos(), yield_view).run()
```

- Both forms draw the same screen. A view that yields reads top to bottom, and `if` and `for` replace
  `x if c else None` and building lists; the examples and the demo are written this way. A short node is still a
  call: `yield Row(Text("name"), Input(m.name))`.
- `with` works on the containers whose children are a plain list: `Row`, `Col`, `Wrap`, `Layers`, `Grid`, `Box`,
  `Panel`, `Modal`, `Align`, `Center`, `Viewport`, and `Dock`, where the block is the body and the edges stay
  keywords (`with Dock(top=Header("app"), bottom=Footer()):`). Several nodes in a one-child container make a
  column. A container takes its children as arguments or from its block, not both; `with` outside a view that
  yields is an error.
- One `with` opens several containers, each inside the one before it:
  `with Center(grow=1), Panel(title="card"), Col(gap=1):`.
- `yield from part(m)` puts the nodes of another generator in the open container, as if they were written there;
  `yield part(m)` makes them a column of their own.
- What a view yields shares the screen like any column: the node that takes the free rows says so
  (`with Dock(bottom=Footer(), grow=1):`).
- Wherever a node goes, a generator is a column: `Panel(rows(m))`, `lazy(part, item)`, a screen's or a dialog's
  view, `render_to_string(view(m), 40, 10)`. The column grows when something in it grows.

### Widgets: state, callbacks and `value=`

A widget receives its state from the model: `Input(m.draft)`, `List(m.tasks)`, `Select(m.mode)`. Events go to
named callbacks on the widget, with the same name for the same kind of event everywhere: `on_click` (a button),
`on_change` (a new value), `on_pick` (an item chosen in a list, table, tree, menu or drawing), `on_submit` (text
sent), `on_cancel` and `on_close`. A callback is `(model)` or `(model, value)`, chosen by its arity, and returns
the model or `(model, cmd)`.

```python
from tuitela import Button, Checkbox, Col, Input, Panel, Row, Text, fx


class Signup(Model):
    name: Field = Field()
    agree: bool = False
    saved: tuple[str, ...] = ()


def set_agree(m: Signup, agree: bool) -> Signup:
    return m.set(agree=agree)


def add(m: Signup, name: str):
    if not name.strip():
        return m
    return m.set(saved=(*m.saved, name.strip()), name=Field()), fx.toast("saved", "success")


def remove(m: Signup, i: int) -> Signup:
    return m.set(saved=m.saved[:i] + m.saved[i + 1:])


def saved_row(i: int, name: str):
    return Row(Text(name, grow=1), Button("Remove", on_click=remove, value=i))


def signup_view(m: Signup):
    return Col(
        Panel(Input(m.name, placeholder="your name", on_submit=add), title="name"),
        Checkbox(m.agree, "I accept the terms", on_change=set_agree),
        *(saved_row(i, name) for i, name in enumerate(m.saved)),
        Footer(),
    )


App(Signup(), signup_view).run()
```

- Each state object appears once in the model; the App finds it by identity.
- Plain values (`bool`, `int`, `float`, `str`) cannot be found by identity, so their widgets take the value and
  an `on_change` callback: `Checkbox`, `Switch`, `Slider`, `RadioGroup`, `Tabs`, `Paginator`.
- `value=` replaces the event's value: `Button("Remove", on_click=remove, value=i)` calls `remove(m, i)`. This
  is how per-item actions work without lambdas.
- `Clickable(node, on_click=fn, value=i, tip="...")` makes any node a click target.
- `Autocomplete(m.draft, suggestions=rows, index=m.menu, columns=True)` is a command line: the names in columns
  over the field and the description of the marked one in a box. `ModalEditor(commands=...)` shows the same
  over its `:` prompt, with a fuzzy match, and `info=` puts the app's own text on its status line.
  `fuzzy_filter(text, rows)` keeps the rows whose letters appear in order, best first: the same match for rows
  of your own.
- `Help(pairs, rows=True)` lists a shortcut per line: in a `Panel` with a title, the menu of a key.
  `Finder(m.files, preview=show, boxed=True)` draws the list and the preview in a box each, and
  `fx.find(..., boxed=True)` opens it that way, with no window around it.
- `solid=True` is a second look, blocks of color instead of brackets and lines: a `Button` always filled with
  its variant's color (the focused one is lighter, bold and underlined), the marks of a `Checkbox`, a
  `RadioGroup` and a `Stepper`, a `Switch` that says ON or OFF, a filled `Slider`, the active tab of `Tabs`, and
  `Header` and `Footer` as bars. `look.set(solid=True)` makes it the default of every widget that does not say, the
  buttons of the dialogs included.
- `List`, `Table` and `Tree` also take a plain sequence; the App then keeps the marked row. Use `ListState`,
  `TableState` or `TreeState` when the model needs the index.

### Focus

Focus lives in the App, not in your model. The first widget drawn starts with it; tab and shift+tab follow the
order of the view; a click focuses the widget under the pointer; `focusable=False` keeps a widget out of the
tab order. From code, `fx.focus("path")` focuses the widget whose state is at that field path, and `fx.focus_back()`
returns to where the focus was:

```python
from tuitela import List, fx


class Search(Model):
    items: ListState = ListState(("apple", "banana", "cherry"))
    query: Field = Field()
    searching: bool = False


search = Update()


@search.key("/", help="search", unless="searching")
def start_search(m: Search):
    return m.set(searching=True), fx.focus("query")


def stop_search(m: Search):
    return m.set(searching=False), fx.focus_back()


def search_view(m: Search):
    field = Input(m.query, placeholder="search", on_submit=stop_search, on_cancel=stop_search) if m.searching else None
    shown = tuple(i for i in m.items.items if m.query.value in i)
    return Col(field, List(shown), Footer())


App(Search(), search, search_view).run()
```

A `Panel` lights its border when the focused widget is inside it. If the focused widget disappears, the focus
moves to the nearest one.

### Dialogs and effects

An effect is returned as the cmd. Every effect and dialog lives in one namespace, `fx`: `from tuitela import fx`,
then `fx.toast(...)`, `fx.confirm(...)`, `fx.work(...)`. Dialogs call your callbacks with the answer. Each one is a
modal screen made of real widgets, so the mouse, the wheel and paste work in it, and dialogs stack.

```python
from functools import partial

from tuitela import Change, Setting, fx, remove_at


class Doc(Model):
    title: str = "untitled"
    lines: tuple[str, ...] = ("one", "two", "three")
    wrap: bool = False
    words: int = 0


def rename(m: Doc, title: str) -> Doc:
    return m.set(title=title)


def delete_line(m: Doc, *, line: int) -> Doc:
    return m.set(lines=remove_at(m.lines, line))


def changed(m: Doc, change: Change) -> Doc:
    return m.set(**{change.key: change.value})


def counted(m: Doc, words: int) -> Doc:
    return m.set(words=words)


def count_words(text: str) -> int:
    return len(text.split())


def picked(m: Doc, command: str):
    return m, fx.toast(f"picked {command}")


doc = Update()


@doc.key("r", help="rename")
def ask_title(m: Doc):
    return m, fx.prompt("New title?", text=m.title, on_submit=rename)


@doc.key("x", help="delete line")
def ask_delete(m: Doc):
    return m, fx.confirm("Delete the first line?", yes="Delete", danger=True, on_yes=partial(delete_line, line=0))


@doc.key("p", help="commands")
def commands(m: Doc):
    return m, fx.find([("Save", "save", "ctrl+s"), ("Export", "export", "")], title="Commands", on_pick=picked)


@doc.key("s", help="settings")
def options(m: Doc):
    return m, fx.settings([Setting("wrap", "Wrap lines", m.wrap)], on_change=changed)


@doc.key("w", help="count")
def count(m: Doc):
    return m, fx.work(partial(count_words, " ".join(m.lines)), on_done=counted, name="count")


def doc_view(m: Doc):
    return Col(Text(f"{m.title}: {len(m.lines)} lines, {m.words} words"), *(Text(line) for line in m.lines),
               Footer())


App(Doc(), doc, doc_view).run()
```

When a callback needs more than the model and the answer, give it with `functools.partial`, as keyword
arguments after the model: `on_yes=partial(delete_line, line=0)` calls `delete_line(m, line=0)`. Do not park
that context in the model while the dialog is open.

| Effect | Callbacks |
|---|---|
| `fx.confirm(question, yes=, no=, danger=)` | `on_yes(m)`, `on_no(m)` |
| `fx.prompt(question, text=, placeholder=)` | `on_submit(m, text)`, `on_cancel(m)` |
| `fx.choose(question, options)` | `on_pick(m, option)`, `on_cancel(m)` |
| `fx.alert(*body, title=)` | `on_close(m)` |
| `fx.find(items, preview=)`: items are `str`, `(text, value)` or `(text, value, note)`; `ListGroup(label)` puts a header over them | `on_pick(m, value)`, `on_cancel(m)` |
| `fx.menu(items, at=(x, y))` | `on_pick(m, label)`, `on_cancel(m)` |
| `fx.pick_file(start, only_dirs=, save=, name=)` | `on_pick(m, path)`, `on_cancel(m)` |
| `fx.pick_date(initial)` | `on_pick(m, date)`, `on_cancel(m)` |
| `fx.pick_color(initial)` | `on_pick(m, "#rrggbb")`, `on_cancel(m)` |
| `fx.pick_theme()` | `on_pick(m, name)`, `on_cancel(m)` |
| `fx.settings([Setting(...)])`: on/off, `options=` or a number with `minimum=`, `maximum=` | `on_change(m, change)` on each change, `on_close(m)` |
| `fx.work(fn, name=, own_thread=, stop=)` | `on_done(m, result)`, `on_progress(m, value)`, `on_error(m, "Type: message")`, `on_cancel(m)` |
| `fx.run(argv)`: hands the terminal to a program (an editor, a pager) | `on_done(m, returncode)` |

Other effects: `fx.toast(message, kind, title, subtitle=)` (a box in the corner, its border in the color of the
kind, the title on the top border and the subtitle on the bottom one), `fx.copy(text)` (clipboard over OSC 52),
`fx.screenshot(path)` (the frame on screen to a file: `.svg`, `.ans` or plain text),
`fx.focus(path)`,
`fx.focus_back()`, `fx.push(...)`, `fx.pop(value)`, `fx.send(msg)` and `fx.cancel(name)` for a running job.

`work` runs a function or a generator in a thread, or an async function or async generator on the event loop.
Each `yield` calls `on_progress`. A new job with a running job's name replaces it. A job with no `on_error`
shows its error in a toast, so a failure is never silent.

Thread jobs share the loop's pool of threads. A job that never ends takes `own_thread=True`, so it does not hold
one of them, and `stop=True` to be called as `fn(stop=event)`, a `threading.Event` set when the job is cancelled:

```python
def ping(stop):
    while not stop.wait(1):  # sleeps 1 s; a cancel wakes it at once
        yield measure()


def start(m):
    return m, fx.work(ping, name="ping", own_thread=True, stop=True, on_progress=pinged)
```

As the app ends, every job is told to stop and the ones on threads of their own get half a second to finish, so a
job's `finally` runs.

### Screens and your own dialogs

`fx.push(model, view, update=None, on_close=fn)` opens a screen with its own model, view and update. `fx.pop(value)`
closes it and calls `on_close(parent_model, value)`. With `modal=True` the screen is a dialog: esc, ctrl+c or a
click outside the `Modal` closes it with `fx.pop()`. The built-in dialogs are written this way.

```python
from tuitela import Modal, fx


class Rename(Model):
    name: Field


def submitted(r: Rename, text: str):
    return r, fx.pop(text)


def rename_view(r: Rename):
    return Modal(Text("New name:"), Input(r.name, on_submit=submitted), title="Rename", width=40)


def renamed(m: Doc, text: str | None) -> Doc:
    return m if text is None else m.set(title=text)


@doc.key("f2", help="rename")
def open_rename(m: Doc):
    return m, fx.push(Rename(Field(m.title)), rename_view, on_close=renamed, modal=True)
```

### Timers

```python
class Stopwatch(Model):
    seconds: int = 0
    running: bool = True


ticks = Update()


@ticks.every(1, when="running")
def second(m: Stopwatch) -> Stopwatch:
    return m.set(seconds=m.seconds + 1)


@ticks.key("p", help="pause")
def pause(m: Stopwatch) -> Stopwatch:
    return m.set(running=not m.running)


def clock_view(m: Stopwatch):
    return Col(Text(f"{m.seconds}s"), Footer())


App(Stopwatch(), ticks, clock_view).run()
```

The App starts the timer when `when=` turns true and stops it when it turns false. No message class and no
thread are needed.

### Sub-models: `mount` and `Scope`

A large app splits into parts that each have a model, an update and a view. `update.mount(path, sub_update)`
sends messages to the sub-model at `path`: its shortcuts (also in the footer), timers and callbacks work on
it. `Scope(child, path)` makes the widgets drawn inside it work on that sub-model.

```python
class Player(Model):
    volume: int = 5
    muted: bool = False


class Page(Model):
    draft: Field = Field()
    sent: tuple[str, ...] = ()


class Main(Model):
    player: Player = Player()
    left: Page = Page()
    right: Page = Page()


player = Update()


@player.key("+", help="louder", unless="muted")
def louder(p: Player) -> Player:
    return p.set(volume=p.volume + 1)


main = Update()
main.mount("player", player)  # `+` reaches m.player through `player`


def send_text(p: Page, text: str):  # works on a Page, not on Main
    return p.set(sent=(*p.sent, text), draft=Field()), fx.focus("draft")


def page_view(p: Page):
    return Col(Text(f"{len(p.sent)} sent"), Input(p.draft, on_submit=send_text))


def main_view(m: Main):
    pages = Row(Scope(page_view(m.left), "left", grow=1), Scope(page_view(m.right), "right", grow=1), gap=2)
    return Col(Text(f"volume {m.player.volume}"), pages, Footer())


App(Main(), main, main_view).run()
```

The path is a field name, a dotted path (`"pages.1"`) or a tuple (`("pages", 1)`). It can also be a property of
the model, so the open page of a gallery can be mounted: `update.mount(Shell.path, Shell.page_update)`.
`update.mount(other)` adds another `Update` on the same model, to split a big update by screen.

### Animation

Animated widgets read the App's clock and ask for their next frame. Your model needs no frame counter and no
tick message.

```python
from tuitela import Spinner
from tuitela.widget import Node, frame_now


class Blink(Node):
    """A dot that blinks twice a second, with no code in update."""

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 1, 1

    def _render(self, buf, rect) -> None:
        dot = "●" if frame_now(buf, 2) % 2 == 0 else " "
        buf.put(rect.x, rect.y, dot, self.style.cell, rect)


def busy_view(m: Stopwatch):
    return Row(Spinner(), Text(" working "), Blink(style="$warning"))


App(Stopwatch(), busy_view).run()
```

`Spinner`, `Shimmer`, `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`, `Clock` and `Timer` work this way.
`Tween` (`ease="out"`; also "linear", "in", "in_out", "bounce" or your own function), `pulse`, `blend` and
`gradient` help with values and colors. Everything to write your own widget is in `tuitela.widget`: `Node`,
`Widget`, `Component`, `Buffer`, `Rect`, `frame_now`.

### Themes

Colors are theme tokens: `$primary`, `$secondary`, `$success`, `$warning`, `$error`, `$fg`, `$muted`, `$bg`,
`$surface` and `$border`. A style is a string (`"bold $primary on $surface"`) or a `Style`.

```python
from tuitela import Style, Theme


ember = Theme("ember", bg="#101010", surface="#1c1c1c", fg="#e0e0e0", muted="#808080", border="#303030",
              primary="#ff8800", secondary="#00aaff", success="#00c060", warning="#e0b000", error="#e04040")


def themed_view(m: Stopwatch):
    link = Text(("docs", Style(link="https://github.com/oornnery/tuitela")))  # a clickable link (OSC 8)
    return Col(Text("ember", style="bold $primary"), link)


App(Stopwatch(), themed_view, theme=ember).run()
App(Stopwatch(), themed_view, theme="nord").run()
```

There are 13 built-in themes: `tokyo-night` (the default), `catppuccin-mocha`, `catppuccin-latte`, `dracula`,
`everforest`, `gruvbox`, `kanagawa`, `light`, `nord`, `one-dark`, `rose-pine`, `solarized-dark` and
`solarized-light`. `ctrl+t` opens the theme picker with a live preview; `fx.pick_theme()` does the same from code.
The color mode (truecolor, 256, 16, none) is detected and `NO_COLOR` is respected.

The theme, the default border, the solid look, the color mode and the default look of each widget with more than
one (tabs, input, progress, spinner, table grid, tree guides, paginator) are the library's look, kept in one object,
`look`. A widget's own option wins over it. `App(theme=, border=)` is a shortcut for it; from an update,
`fx.look(...)` changes it and draws the whole screen again. The gallery's `L` opens a dialog with all of them.

```python
from tuitela import fx, look

look.set(theme="nord", border="rounded", solid=True, colors="256")
look.set(tabs="pill", input="box", grid="full", spinner="arc")  # every Tabs, Input... that does not say
print(look.theme.name, look.border, look.solid, look.tabs)  # nord rounded True pill
print(look.choices["tabs"])  # ("line", "box", "pill"): what each of these accepts


def go_dark(m: Stopwatch):
    return m, fx.look(theme="dracula")
```

### Testing

`tuitela.testing.Tester` drives the whole App without a terminal: focus, widgets, dialogs and toasts.

```python
from tuitela.testing import Tester, assert_snapshot

t = Tester(App(Signup(), signup_view), (60, 12))
t.click("name").type("Ada").press("enter")  # click a widget by the field path of its state
assert t.model.saved == ("Ada",) and "saved" in t.toasts
t.press("tab", "tab", "enter")  # the Remove button
assert t.model.saved == ()
assert_snapshot(t.app, 60, 12, "snapshots/signup.txt")
```

- `press`, `type`, `click(target)` (an id or key, a point `(x, y)`, or `click(text="Save")`), `scroll`, `paste`, `drag`, `hover`, `resize` and `send(msg)` drive it;
  `batch(*msgs)` applies messages read together, as one terminal read.
- `t.model`, `t.dialog` (the open dialog's model), `t.screen()`, `t.focus` and `t.toasts` read it.
- `t.tick()` fires each active `@update.every` timer once; timers do not run on their own.
- `Tester(app, cmds=True)` runs thread cmds, `work` and the App's `init` inline, to the end.

`assert_snapshot(node_or_app, width, height, path)` compares the frame with a file. A missing file fails; write
or rewrite snapshots with `TUITELA_UPDATE_SNAPSHOTS=1`.

The pilot drives the real event loop, headless or in a terminal:

```python
async def script(pilot):
    await pilot.press("+")
    await pilot.press("+")
    await pilot.wait_for("value: 2")


final = App(Counter(), {"+": inc}, view).run(autopilot=script, headless=True)
assert final.count == 2
```

A recorded tour: with `record=` and `tour=Tour()` the script runs at a human pace (`Tour(typing=0.08, step=0.6)`),
and the recording shows the pointer, a ripple on each click and the keys pressed (`pointer=False`,
`captions=False` turn them off). Without a recording the same script runs at once.

```python
from pathlib import Path

from tuitela import Tour, cast_to_svg, export_gif

App(Counter(), {"+": inc}, view, record="tour.cast").run(autopilot=script, headless=True, tour=Tour())
Path("tour.svg").write_text(cast_to_svg("tour.cast"), encoding="utf-8")  # an animated SVG, nothing to install
export_gif("tour.cast", "tour.gif")  # a GIF, through the external `agg` when it is on PATH
```

A tour file keeps the steps as data, so the recording can be made again with one command
(`uv run tuitela tour docs/tours/todo.toml`, Python 3.11 or newer):

```toml
app = "../../examples/todo.py:Todos"   # a .py file or a module, and an App or the model's class in it
size = [60, 16]
cast = "todo.cast"                     # written beside the file, or in `--out DIR`
svg = "todo.svg"
steps = [
    { click = "draft" },
    { type = "buy milk" },
    { press = "enter" },
    { wait_for = "task added" },
    { screenshot = "todo-added.svg" },
]

[tour]
step = 0.6
```

Steps: `type`, `press` (a key or a list), `click` and `hover` (an id, or a list such as `["todos", 0]`), `wait_for`,
`pause` and `screenshot`.

### Performance

Only the cells that changed are written, inside one synchronized update. When a band of rows scrolls, the
terminal moves it and only the new rows are sent. A flood of messages from a worker is drawn at most 30 times a
second, while keys still draw at once.

For long lists, `each(items, fn, *shared)` builds one subtree per item and reuses it while the item (and
`shared`) stay equal; `lazy(fn, *args)` does the same for one expensive part of a view:

```python
from tuitela import each, lazy


class Feed(Model):
    lines: tuple[str, ...] = tuple(f"message {i}" for i in range(10_000))
    compact: bool = False


def line_view(line: str, compact: bool):
    return Text(line if compact else f"· {line}")


def summary(count: int):
    return Text(f"{count:,} messages", style="$muted")


def feed_view(m: Feed):
    return Col(lazy(summary, len(m.lines)), Viewport(Col(*each(m.lines, line_view, m.compact)), grow=1))


App(Feed(), feed_view).run()
```

`List`, `Table`, `Tree` and `Log` draw only the visible rows; the modal editor and `TextArea` read only the lines
on screen; Markdown is parsed by block and cached; a `Viewport` draws only its window. A built node never
changes, which is what makes these caches safe.

To see where the time goes, run any app with `TUITELA_PROFILE=1`: it prints per-frame times by phase (view,
render, diff, write) when the app ends. `App(meter=True)` with a `FrameMeter()` in the view shows the same
numbers live.

![The stress example: every load at once with the frame meter](docs/images/stress.svg)

## Catalog

Every public name, from `tuitela`. The demo (`uv run tuitela`) shows each widget live, with its code.

**App and model**

- `App`: runs a model, an update and a view; `run()` returns the final model. `AppKeys`: its own keys (quit,
  theme picker, `?` help panel with every active key (`esc` closes it), `ctrl+p` command palette, screenshot, recording).
  `App(toasts="top-right", toast_bar=True)`: where toasts show and a bar of their time left.
  `App(settings="myapp")` keeps the look (theme, border, widget looks) between runs, in the user's config
  folder, or in the file a `Path` names.
  `App(accessible=True)` (or `TUITELA_ACCESSIBLE=1`): plain lines a screen reader can follow. `run_inline`: a
  small app below the prompt.
- `Model`: base of the state (a frozen dataclass with `.set`). `Field`: editable text with cursor, selection
  and undo.
- `Update`: decorators `key`, `on`, `every`, `fallback` and `mount`.
- `Quit`, `fx.quit`: end the app (`fx.quit` asks first with `confirm_quit`, which
  returns a question text or a dialog of its own, such as `fx.choose`). `Resize`: the terminal size.
- Messages: `Key`, `Click`, `Release`, `MouseMove`, `Scroll`, `Paste`, `FocusIn`, `FocusOut`, `SetLook`.
- Tuple helpers: `set_at`, `insert_at`, `remove_at`, `move` (`by=` steps or `to=` a position), `clamp`, `approach`.
- Drag and drop: `Drag`, `drag_ghost`, `dropped_paths`, `move_between`.

**Effects and dialogs**, all in `fx` (`from tuitela import fx`)

- `fx.toast` (`Toast`, drawn by `Toasts`); `fx.copy`; `fx.focus`, `fx.focus_back`; `fx.send`; `fx.push`,
  `fx.pop`; `fx.run`; `fx.look`; `fx.quit`.
- `fx.work`, `fx.cancel`: background jobs.
- `fx.confirm`, `fx.prompt`, `fx.choose`, `fx.alert`, `fx.find`, `fx.menu`: questions and pickers.
- `fx.pick_file`, `fx.pick_date`, `fx.pick_color`, `fx.pick_theme`, `fx.settings` with `Setting` and `Change`;
  `ThemePicker`.

**Layout**

- `Row`, `Col`, `Stack`: side by side or stacked. `Wrap`: breaks onto new lines. `Grid`, `Span`: cells.
- `Dock`: edges around a body. `Fit`: the child for the width. `Align`, `Center`, `Spacer`: placement.
- `Box`, `Panel` (`kind="warning"`: a callout in the kind's color), `Rule` (`border="dashed"`...): borders,
  titles, padding. `Viewport`: scrolling (the wheel, shift+wheel sideways with `sideways=True`, and its
  scrollbars dragged with the mouse). `SplitPane`, `SplitPaneState`: two panes.
- `Collapsible`, `CollapsibleState`; `Tooltip`; `Layers`, `Modal`: drawing on top.
- `Menu`, `MenuItem`, `MenuState`: menu bar or list with submenus. `Scope`: a view over a sub-model.

**Input**

- `Input` (`password=`, `mask=`, `prefix=`, `suffix=`; `look="box"`, `"underline"` or `"filled"` with a `label=`;
  `unmask`), `TextArea` (tab indents, enter keeps the indentation; shift+tab always leaves it).
- `Button` (`link="https://..."`: a focusable link), `Clickable`, `Checkbox`, `Switch`, `Slider`, `RadioGroup`.
- `Select`, `SelectState`; `Autocomplete`, `AutocompleteState`; `Tags`, `TagsState`; `Calendar`, `CalendarState`.
- `Form`, `FormState`, `FormItem`, `FormField`: declarative forms with validation; `kind="multi"` (a tuple of
  options) and `page=` (a form in steps, with Back and Next).
- `KeyValueEditor`, `KeyValueState`, `KeyValueRow`: editable key-value rows.
- `ModalEditor`, `ModalEditorState`, `EditorCommand`: a Vim-like editor.

**Data**

- `List`, `ListState` (`multi=True` for checkboxes; `ListGroup` headers and `None` separators, `disabled=`,
  `filter=True`); `Table`, `TableState` (sort, edit, drag rows; `cursor="cell"` or `"column"`, `fixed_columns=`,
  `fixed_rows=`, `footer=`, `widths=`, `min_col=`, `grid="full"`...; a cell may be a node:
  `Text("up", badge="success")`, `Sparkline(values)`).
- `Tree`, `TreeNode`, `TreeState` (`guides="bold"`...), with `file_roots`, `json_tree` and `ast_tree`.
- `Tabs` (`body=` the active tab's page, `look="box"` or `"pill"`, `vertical=True`; a row with more tabs than fit
  scrolls to keep the active one in sight; `trailing=` an item after the last tab, such as a "+" that opens a new
  one); `Finder`, `FinderState`,
  `fuzzy_match`; `Log`, `LogState`, `LogHandler` and `Logged` (the `logging` module into a
  `Log`); `Markdown` (`toc=True`: its headings beside it); `Code` (`marks=` in the gutter).
- `Pretty` (any Python value), `Traceback` (an exception), `Bullets` (•, 1., a., i. lists).

**Feedback**

- `Progress` (`look="line"` or `"segments"`; `Task` rows with count, rate and ETA), `Spinner` (`kind="arc"`...),
  `Gauge`, `Sparkline`, `BarChart` and `LineChart` (`format="{:.0f} ms"` for the values; `LineChart(legend=)`
  names its series), `Heatmap`.
- `BigText`, `Shimmer`, `Diff` (`side_by_side=True`), `Paginator`, `Stepper`.
- `Timer`, `TimerState`, `format_duration`; `FrameMeter`.

**Frame**

- `Header`, `Clock`, `Footer`, `Help`, `Breadcrumbs`. `Header(title, left=, center=, right=)` takes a node, a
  text or several in each place: buttons to go back, a search field, a status and actions. `Footer()` dims a shortcut whose key the focused widget takes
  first (a text field types it); a click still runs it. A shortcut given `keep=True` is not dimmed.

**Effects**

- `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`.

**Graphics**

- `Canvas`, `Plot`; `Image` (PNG, GIF, PPM, SVG; `protocol="auto"`, "blocks", "kitty", "sixel" or "iterm2"), `Bitmap`,
  `Pixels`;
  `QRCode`.
- `Diagram`, `Graph`, `GraphNode`, `GraphEdge`, `GraphView`, `Sequence`, `SequenceView`. A sequence is also a call
  ladder: `message`, `reply`, `note` and `stream` (a two-way line) take `aside="+0.213"` and `style=`, and
  `SequenceView(calls, selected_step=m.step, on_pick_step=show)` marks a step with ↑/↓ or a click. Inside
  `Viewport(..., anchor="bottom")` it follows a ladder that grows and keeps the marked step in view;
  `sticky=True` keeps the participants on top, `gap=1` puts a blank row above each step and
  `calls.detail("Alice", "10.0.0.1")` a second line in a participant's box. `compact=True` draws a step per row,
  with the text in the arrow and the participants without boxes, across the whole width. `detail=` in a message is a
  muted line under its arrow, for an address or a codec.
- `NodeEditor`, `NodeEditorState`, `NodeBox`, `Wire`.

**Terminal**

- `Terminal`, `TerminalState`: a shell or any program inside a widget (Linux, macOS and
  Windows 10 1809 or newer, through ConPTY).

**Drawing and styles**

- `Text` (`badge="success"`: a chip), `markup`: styled text. `each`, `lazy`: cached subtrees. `render`,
  `render_to_string`, `save_frame`.
- `Style`; `Theme`, `THEMES`.
- `look`: the theme, the default border, the solid look, the color mode and each widget's default look
  (`look.set(...)`, `look.theme`, `look.tabs`...).
- `Tween`, `Spring` (a value that follows its target), `pulse`, `blend`, `gradient`.
- `Pilot`: drives a running App (see [Testing](#testing)).

**Your own widgets**, in `tuitela.widget` (`from tuitela.widget import Node, Widget`)

- `Node`, `Widget`, `Component`: the bases. `Buffer`, `Rect`: what `_render` gets. `frame_now`: animation.
- `BrailleCanvas`, `Copies` (a click target that copies), `slide`, `area_text`, `decode_png`, `decode_gif`,
  `decode_ppm`.

## Examples

Run them from a clone of the repository. Every screenshot and animation is in the [gallery](docs/README.md).

**Counter** (`uv run python examples/counter.py`): the first app above. `+` and `-` or the buttons change the value,
which turns red below zero.

![Counter: the keys, then the buttons](docs/images/counter-demo.gif)

[Still image](docs/images/counter.svg)

**Todo** (`uv run python examples/todo.py`): a list, a text field, a confirm dialog, focus moves and an undo
for the task just deleted.

![Todo: adding a task, checking it and clearing the done ones](docs/images/todo-demo.gif)

[Still image](docs/images/todo.svg)

**Pomodoro** (`uv run python examples/pomodoro.py`): focus and break cycles with `@update.every`, `BigText`, a
gradient `Progress` and a `Slider` for the length. Every fourth break is a long one.

![Pomodoro: a one-minute cycle, paused, then skipped to the break](docs/images/pomodoro-demo.gif)

**Countdown** (`uv run python examples/countdown.py`): several timers at once, with a name when you type one
(`tea 3:00`), big digits or an arc, and fireworks when one ends.

![Countdown: a preset and a custom timer, digits then the arc, fireworks at the end](docs/images/countdown-demo.gif)

**Explorer** (`uv run python examples/explorer [folder]`): a file tree with image, code, Markdown and hex
previews, bookmarks, sizes and guarded file actions. The preview follows a file that another program changes.

![Explorer: a text file, Markdown, an image and code in the preview](docs/images/explorer-demo.gif)

[Still image](docs/images/explorer.svg)

**Monitor** (`uv run python examples/monitor`): a chart per metric (cores, memory, network, disks) and a process
table or tree, read from `/proc` on Linux and simulated elsewhere.

![Monitor: live readings, the process tree and a filter](docs/images/monitor-demo.gif)

[Still image](docs/images/monitor.svg)

**Editor** (`uv run python -m examples.editor [file]`): a modal editor with buffers, a file tree, a finder and
project search. It asks before saving over a file that changed on disk; `:e!` reads it again.

![Editor: a change, the file tree and a substitution](docs/images/editor-demo.gif)

[Still image](docs/images/editor.svg)

**Pipeline** (`uv run python examples/pipeline.py`): dataflow on the node editor. Boxes and wires move with the
mouse or the keys, and every value is recomputed when something changes.

![Pipeline: a number changes, then a box is added and undone](docs/images/pipeline-demo.gif)

**Terminal** (`uv run python examples/terminal.py`): your shell inside a panel (`cmd.exe` on Windows).

![Terminal: a few commands in a shell](docs/images/terminal-demo.gif)

**Mux** (`uv run python examples/mux.py`): a terminal multiplexer with splits, tabs, zoom and typing into every
pane at once.

![Mux: a split to the right, one below, a command in each pane and a zoom](docs/images/mux-demo.gif)

**Inline** (`uv run python -m examples.inline [name]`): small UIs inside a plain script: confirm, lists, text,
masked input, password, progress, spinner and table. Without a name they run one after the other.

![Inline: a question, a choice and a progress bar inside a plain script](docs/images/inline-demo.gif)

**Stress** (`uv run python examples/stress.py`): a 100,000-row table, a log fed thousands of lines a second,
charts at 60 fps and a long Markdown document, all at once, with the frame meter.

![Stress: every load at once, with the frame meter](docs/images/stress-demo.gif)

[Still image](docs/images/stress.svg)

**Chat** (`uv run --group chat python -m examples.chat`): an AI chat that streams answers, mentions files with
`@`, runs `/commands` and asks before writing files or running commands. It needs `OPENROUTER_API_KEY`; the
file tools stay inside the folder of the conversation, and commands start there.

Several conversations run at once, each in its own project: `ctrl+n` opens one while the others go on, `alt+↑` and
`alt+↓` move between them, `ctrl+g` finds one and `/project` opens another folder. The list on the left (from 134
columns; a summary line on a narrower terminal) says what each agent is doing: Working, Needs input, Ready for
review, Failed or Idle.

The assistant hands work to three sub-agents (an explorer and a reviewer that only read, and a worker that writes),
and leaves commands such as a development server running. The Tasks section on the right and `/tasks` show what each
one is doing, with a button to stop it; the commands stop when the chat closes. Agents of different conversations
write to each other: a message wakes an idle one, up to five times in a row until you write again, and what it does
then always asks first, whatever the mode of its conversation.

`f6` opens the files of the project beside the conversation (in its place under 114 columns): the tree and the
previews of the explorer example, and `enter` or `/edit` opens a file in the modal editor, which opens and saves only
inside the project. An open file follows what the agent writes; one with unsaved changes is kept, and saving it asks
first. `f7` is focus mode: only the conversation, the files when they are open, the field and the permission mode.

The panel on the right (`ctrl+b`) shows how full the context is, the plan the assistant wrote, its tasks, the files it
changed and read, the tools it used, the instructions it follows and what it remembers. A changed file opens its diff,
and a conversation stays Ready for review until you have looked at them all. The instructions are the project's
`AGENTS.md` or `CLAUDE.md`. The memory is a folder of notes per project, kept in `~/.local/state/tuitela-chat`, outside
the repository; in `read-only` a new note asks first. On a narrow terminal, which has no panel, `/plan`, `/tasks`,
`/changes` and `/memory` open the same things.

`f8` opens the debug pane: each request to the model, answer and tool of the assistant and its sub-agents, with how long
it took; a click on a step shows its full text, up to 8,000 characters.

![Chat: the assistant at work, with its plan, the files it changed and the debug pane](docs/images/chat-agent.svg)

![Chat: the opening logo, the / menu and the /model picker](docs/images/chat-demo.gif)

[Still image](docs/images/chat.svg)

**Games**, each one file: models, keys and timers, and a board drawn by a small `Node` of its own.

- **Snake** (`uv run python examples/snake.py`): arrows, WASD or hjkl; it speeds up as it eats; `b` switches
  walls and wrap.
- **Merge** (`uv run python examples/merge.py`): slide equal tiles together on a 4x4 board; `u` takes back up to
  50 moves.
- **Blocks** (`uv run python examples/blocks.py`): falling pieces with a landing shadow, the next three pieces, a
  hold slot and rows that clear.

![Snake: the snake goes after the food](docs/images/snake-demo.gif)
![Merge: tiles slide and merge into bigger ones](docs/images/merge-demo.gif)
![Blocks: pieces moved, turned and dropped into the well](docs/images/blocks-demo.gif)

## The demo

`uv run tuitela` (or `tuitela` after `pip install tuitela`) opens a gallery of 64 pages: every widget and its
options, live, next to the code that draws it. The search field (`ctrl+p`) finds a page or a command,
`ctrl+b` folds the menu to its icons, `alt+↑` and `alt+↓` open the previous and the next page, `ctrl+t` changes the
theme and `f12` saves an SVG of the screen. The
[reference](docs/README.md#reference) has every page with an animation of it in use and its sample code.

| | |
|---|---|
| ![Text and styles](docs/images/demo-text.svg) | ![Layout](docs/images/demo-layout.svg) |
| ![Form](docs/images/demo-form.svg) | ![Table](docs/images/demo-table.svg) |
| ![Charts](docs/images/demo-charts.svg) | ![Graphics](docs/images/demo-graphics.svg) |
| ![Dashboard](docs/images/demo-dashboard.svg) | ![A confirm dialog over a page](docs/images/demo-dialog.svg) |

## Status

tuitela is young: version 0.x, and the API can still change. What exists: the Elm core, automatic wiring
and focus, every widget in the catalog, dialogs, workers, themes, mouse and selection, inline apps, the test
driver, snapshots and the examples above. What is missing or limited:

- an app that reads the whole text of a huge `Field` on each edit copies it once per edit; typing alone does not.

[ROADMAP.md](ROADMAP.md) has the full list.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the setup, the checks and the conventions. AI coding agents start
at [AGENTS.md](AGENTS.md).

## License

MIT. See [LICENSE](LICENSE).
