---
name: tuitela
description: Build, change, review or test terminal apps (TUIs) with the Python library tuitela. Use when code imports tuitela, when a project depends on it, or when someone asks for a terminal UI, dashboard, form, picker or dialog in Python with tuitela. Says which widget, layout, effect or state to use for each case, the patterns the library expects and the mistakes to avoid.
license: MIT
---

# tuitela

A terminal UI library for Python 3.10+, with no runtime dependencies. An app is an immutable model, an `update`
that returns the next model, and a `view` that draws it. Widgets take their state straight from the model.

tuitela is 0.x and its API changes between versions. Never guess a name or an option: check the installed version.

```bash
python -c "import tuitela; help(tuitela.Table)"
```

`uvx tuitela` opens a gallery of every widget with its code. The same samples are in the
[reference](https://github.com/oornnery/tuitela/blob/main/docs/README.md#reference).

Choosing a widget, a container or a dialog: read [references/choosing.md](references/choosing.md).
Arranging a whole screen (sidebar, list and detail, workbench, dashboard, chat, board): copy from
[references/layouts.md](references/layouts.md).

## The shape of an app

```python
from functools import partial

from tuitela import App, Button, Field, Footer, Input, List, ListState, Model, Panel, Row, Spinner, Text, Update, fx


class Note(Model):
    title: str
    done: bool = False


class Notes(Model):
    notes: ListState = ListState(())
    draft: Field = Field()
    loading: bool = False

    @property
    def empty(self) -> bool:
        return not self.notes.items


update = Update()


def fetch(count: int) -> tuple[Note, ...]:  # slow work: no model in here
    return tuple(Note(f"note {i}") for i in range(count))


def loaded(m: Notes, notes: tuple[Note, ...]) -> Notes:
    return m.set(notes=m.notes.with_items(notes), loading=False)


def failed(m: Notes, error: str):
    return m.set(loading=False), fx.toast(error, "error")


@update.key("r", help="reload", unless="loading")
def reload(m: Notes):
    return m.set(loading=True), fx.work(partial(fetch, 3), name="load", on_done=loaded, on_error=failed)


def add(m: Notes, title: str):
    if not title.strip():
        return m
    return m.set(notes=m.notes.add(Note(title.strip())), draft=Field()), fx.toast("added", "success")


def toggle(m: Notes, note: Note) -> Notes:
    return m.set(notes=m.notes.replace(note.set(done=not note.done)))


def clear(m: Notes) -> Notes:
    return m.set(notes=ListState(()))


@update.key("c", help="clear", unless="empty")
def ask_clear(m: Notes):
    return m, fx.confirm("Remove every note?", yes="Remove", danger=True, on_yes=clear)


def note_row(note: Note) -> Text:
    return Text(note.title, style="strike $muted" if note.done else None)


def view(m: Notes):
    with Panel(title="Notes", grow=1):
        yield List(m.notes, render=note_row, on_pick=toggle, empty="no notes yet")
    with Panel(title="New note"):
        yield Input(m.draft, placeholder="title", on_submit=add)
    if m.loading:
        yield Row(Spinner(), Text("loading"), gap=1)
    yield Button("Reload", on_click=reload)
    yield Footer()


app = App(Notes(), update, view)

if __name__ == "__main__":
    app.run()
```

And its test, with no terminal:

```python
from tuitela.testing import Tester

t = Tester(App(Notes(), update, view), (60, 20), cmds=True)  # cmds=True runs fx.work inline
t.click("draft").type("buy milk").press("enter")
assert t.model.notes.items == (Note("buy milk"),) and "added" in t.toasts
t.click(text="Reload")
assert len(t.model.notes.items) == 3 and not t.model.loading
```

## Rules

**State**

- One `Model` holds everything the app knows. Change it with `.set(...)`, which returns a copy.
- Use tuples, never lists or dicts, for collections: `set_at`, `insert_at`, `remove_at` and `move` help. A widget
  state inside a list or a dict raises an error.
- Each widget state has one place in the model. The same object in two fields raises an error: give each its own
  `Field()`.
- Do not store what can be computed: make it a `@property`. It also names conditions for `when=` and `unless=`.
- Do not store the focus, a frame counter, the theme, or what a dialog is asking about. The App keeps the first
  three; `functools.partial` carries the last one.

**Update**

- A handler is `(model)` or `(model, value)` and returns the model, or `(model, effect)`. Several effects go in a
  list: `return m, [fx.copy(text), fx.toast("copied")]`.
- Callbacks are named functions, not lambdas. For an action on one item, pass `value=`:
  `Button("Remove", on_click=remove, value=i)` calls `remove(m, i)`. For more context, use `partial` with keyword
  arguments: `on_yes=partial(delete, path=path)`.
- Nothing slow in a handler or a view: files, network and subprocesses go in `fx.work`. Its function takes plain
  values and returns a result; only the callbacks see the model.
- An effect does nothing until it is returned. `fx.toast("saved")` on a line of its own is lost.
- Reuse a function: the same one can be a shortcut and the `on_click` of a button.

**View**

- A view only draws: no input or output, no change to anything outside.
- Prefer a view that yields. `with` opens a container, and `if` and `for` do the rest. A container takes its
  children as arguments or from its block, never both.
- The part that should fill the screen says `grow=1`, usually one `Panel`, `List`, `Table` or `Viewport`.
- Never change a node after building it, and never keep one in the model.
- Colors are theme tokens (`$primary`, `$muted`, `$error`...), not hex values, so every theme works.
- End the main view with `Footer()`. It lists the active shortcuts that have a `help=`.

**Keys**

- The focused widget gets a key first. While a text field has the focus, letters are text and `@update.key("d")`
  does not run. Use a `ctrl+` key, or `keep=True` when the shortcut must win over the widget.
- `q`, `ctrl+c`, `ctrl+t`, `ctrl+p` and `?` belong to the App. Change them with `keys=AppKeys(...)`.
- `when=` and `unless=` take the name of a field or property, and also hide the shortcut from the footer.

## Growing

1. **One file** while it fits in a screen or two: model, update, view.
2. **Split the view** into functions that take what they draw: `yield from sidebar(m)`.
3. **Split the state** when a part has its own keys and data: a sub-`Model`, its own `Update`,
   `update.mount("player", player)` for its keys and timers, and `Scope(player_view(m.player), "player")` for its
   widgets.
4. **A widget of your own** last. Try an option of an existing one, then a function that returns nodes, then a
   `Component`; subclass `Node` (drawing) or `Widget` (focus and events) from `tuitela.widget` only to draw
   something new.

## Performance

`List`, `Table`, `Tree` and `Log` draw only the visible rows, so give them all the data. For many custom rows use
`each(items, fn)`; for one expensive part, `lazy(fn, *args)`. Measure before changing anything:
`TUITELA_PROFILE=1` prints the time of each phase when the app ends.

## Testing

- Drive the whole app with `Tester` and check `t.model`, `t.screen()`, `t.toasts` and `t.dialog`.
- `click("draft")` finds a widget by the field path of its state; `click(text="Save")` by what it shows.
- Timers do not run on their own: `t.tick()` fires each active one once.
- `assert_snapshot(app, width, height, path)` compares a whole frame. Create it with
  `TUITELA_UPDATE_SNAPSHOTS=1`, then read the file before trusting it.
- An app needs a real terminal to `run()`. In an agent session or CI, use `Tester` or
  `render_to_string(node, width, height)` to see a screen.

## Before you finish

- Can every action be done with the keyboard, and does the footer show it?
- Is there something to see while it loads, when there is no data and when it fails?
- Does it hold at 80x24? Draw it there with `Tester(app, (80, 24)).screen()`.
- Does anything destructive ask first, with `fx.confirm(..., danger=True)`?
- Is there a test that drives the new behavior?
