# tuitela

A terminal UI library for Python 3.10+, pure Python, with no dependencies. It follows the Elm architecture: an
immutable model, an `update` that handles messages and a `view` that returns the widget tree.

Why: a TUI where the state is one immutable value, widgets need no glue code, and the screen redraws only the
cells that changed. Themes, mouse, dialogs, background jobs and a test driver come built in.

Runs on Linux, macOS and Windows 10+.

## Install

tuitela is not on PyPI yet. Install it from a clone of this repository:

```bash
uv sync               # or: pip install .
```

Inside the clone, `uv run` works with no install step.

## A first app

`examples/counter.py`:

```python
"""Counter: the smallest tuitela app. + and - (or the buttons) change the value; ctrl+t themes; q quits."""

from tuitela import App, Button, Footer, Model, Panel, center, col, markup, row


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
    buttons = row(Button("−", on_click=dec), Button("+", on_click=inc, variant="primary"), gap=2)
    card = Panel(col(markup(f"value: [bold {color}]{m.count}[/]"), buttons, gap=1), title="Counter", padding=(1, 3))
    return col(center(card, grow=1), Footer())


if __name__ == "__main__":
    final = App(Counter(), view, keys={"+": inc, "-": dec}).run()
    print(f"ended at {final.count}")
```

`+` and `-` call `inc` and `dec`. Tab moves between the two buttons; enter, space or a click presses one.
`Footer()` lists the keys; each label is the first line of the function's docstring. `q` quits and `ctrl+t`
opens the theme picker. `run()` returns the final model.

`examples/todo.py` is the next step: a list, a text field, a confirm dialog and focus moves.

## The model

The state is one immutable `Model`. A subclass becomes a frozen dataclass. `.set(...)` returns a changed copy.

```python
class Todo(Model):
    title: str
    done: bool = False


class Todos(Model):
    todos: ListState = ListState((Todo("learn tuitela"), Todo("write a todo app", done=True)))
    draft: Field = Field()
    editing: bool = False

    @property
    def done(self) -> int:
        return sum(t.done for t in self.todos.items)
```

Use tuples, not lists. Widget states (`Field`, `ListState`, `SelectState`...) are immutable models too.

An app has a model, a view and either `keys=` or an `update`:

```python
App(Counter(), view, keys={"+": inc, "-": dec}).run()   # small app: a dict of shortcuts
App(Todos(), update, view).run()                          # the usual form: an Update
```

`Update` builds the update function with decorators:

```python
update = Update()


@update.key("ctrl+s", help="save", when="ready")
def save_key(m: Signup):
    return save(m, m.name.value)
```

- `@update.key(*keys, help=..., when=..., unless=...)`: a shortcut. `help` is the footer label.
- `@update.on(MsgType, attr=pattern, when=..., unless=...)`: any message. Patterns match by type, tuple, function
  or equality: `@update.on(Click, target="reset")` runs when the node drawn with `id="reset"` is clicked.
- `@update.every(seconds, when=...)`: a timer (see below).
- `update.mount("field", sub_update)`: send messages to a sub-model with its own `Update`.
- `update.include(other)`: add the handlers of another `Update`.
- `update.fallback(fn)`: handler for anything nothing else took.

A handler takes `(model)` or `(model, msg)`. It returns the new model, or `(model, cmd)`. The first handler that
matches wins; one that returns `None` passes the message on.

`when=` and `unless=` take a field or property name of the model (truthy means active). A complex condition is a
named `@property` on the model. Shortcuts that are not active also leave the footer.

A cmd is an effect (below), a plain function (runs in a thread), an async function, an async generator (each
`yield` becomes a message) or a list of these.

## Widgets, state and callbacks

A widget receives its state object straight from the model: `Input(m.draft)`, `List(m.todos)`,
`Select(m.mode)`. The App finds where that object lives in the model by identity, routes keys and clicks to it
and writes the new state back. There is no binding code. Each state object must appear once in the model; the
same object at two paths raises a `ValueError`.

Events go to named callbacks on the widget: `on_submit`, `on_click`, `on_change`, `on_select`, `on_pick`...
A callback is `(model)` or `(model, value)`, chosen by its arity, and returns the model or `(model, cmd)`.

```python
def set_agree(m: Signup, agree: bool) -> Signup:
    return m.set(agree=agree)


def save(m: Signup, name: str):
    if not name.strip():
        return m
    return m.set(saved=(*m.saved, name.strip()), name=Field()), toast("saved", "success")


def remove(m: Signup, i: int) -> Signup:
    return m.set(saved=m.saved[:i] + m.saved[i + 1:])


def saved_row(i: int, name: str):
    return row(Text(name, grow=1), Button("Remove", on_click=remove, value=i))


def view(m: Signup):
    return col(
        Panel(Input(m.name, placeholder="your name", on_submit=save), title="name"),
        Checkbox(m.agree, "I accept the terms", on_change=set_agree),
        *(saved_row(i, name) for i, name in enumerate(m.saved)),
        Footer(),
    )
```

Rules:

- Plain values (`bool`, `int`, `float`, `str`) cannot be found by identity. Their widgets take the value and an
  `on_change` callback: `Checkbox`, `Switch`, `Slider`, `RadioGroup`, `Tabs`, `Paginator`.
- `value=` is passed to the callback instead of the event's value. `Button("Remove", on_click=remove, value=i)`
  calls `remove(m, i)`. This is how per-item actions work without lambdas.
- Use named functions, not lambdas.
- `List`, `Table` and `Tree` also take a plain sequence. The App then keeps the marked row and the scroll as view
  state. Use `ListState`, `TableState` or `TreeState` when the app needs the index in its model.

## Focus

Focus lives in the App, not in your model.

- The first widget drawn starts with the focus.
- Tab and shift+tab move through the focusable widgets in the order they are drawn. A click focuses the widget
  under the pointer.
- `focus("draft")` is an effect: it focuses the widget whose state is at that field path. Nested paths use dots:
  `focus("page.form")`. `blur()` clears the focus.
- A `Panel` lights its border when the focused widget is inside it.
- If the focused widget disappears, the focus moves to the nearest one.

A key goes, in order, to: an open dialog or pushed screen; the focused widget, if its state takes the key; tab
and shift+tab; the app's `update`. An open dropdown takes every key until it closes. Paste goes to the focused
widget; the wheel goes to the widget under the pointer.

## Dialogs and effects

Return effects as the cmd. Dialogs call your callbacks with the answer.

```python
@update.key("r", help="rename")
def ask_name(m: Notes):
    return m, prompt("New title?", value=m.title, on_submit=rename)


@update.key("d", help="delete")
def ask_wipe(m: Notes):
    return m, confirm("Delete everything?", yes="Delete", danger=True, on_yes=wipe)


@update.key("p", help="commands")
def commands(m: Notes):
    return m, palette(["save", "export"], on_pick=run)


@update.key("s", help="settings")
def options(m: Notes):
    return m, settings([Setting("wrap", "Wrap lines", m.wrap)], on_change=changed)


@update.key("w", help="count")
def count(m: Notes):
    return m, work(count_words, on_done=counted, on_error=failed, name="count")


@update.key("l", help="load")
def fetch_data(m: Notes):
    return m, load(fetch, on_done=arrived)
```

with callbacks such as:

```python
def rename(m: Notes, title: str) -> Notes:
    return m.set(title=title)


def changed(m: Notes, change: Change) -> Notes:
    return m.set(**{change.key: change.value})


def arrived(m: Notes, data: Resource) -> Notes:
    return m.set(data=data)
```

| Effect | Callbacks |
|---|---|
| `confirm(question, yes=, no=, danger=)` | `on_yes(m)`, `on_no(m)` |
| `prompt(question, value=, placeholder=)` | `on_submit(m, text)`, `on_cancel(m)` |
| `choose(question, options)` | `on_pick(m, option)`, `on_cancel(m)` |
| `alert(*body, title=)` | `on_close(m)` |
| `palette(items)` | `on_pick(m, label)`, `on_cancel(m)` |
| `find(items, preview=)` | `on_pick(m, value)`, `on_cancel(m)` |
| `menu(items, at=(x, y))` | `on_pick(m, label)`, `on_cancel(m)` |
| `pick_file(start, only_dirs=, save=, name=)` | `on_pick(m, path)`, `on_cancel(m)` |
| `pick_date(initial)` | `on_pick(m, date)`, `on_cancel(m)` |
| `pick_color(initial)` | `on_pick(m, "#rrggbb")`, `on_cancel(m)` |
| `pick_theme()` | `on_pick(m, name)`, `on_cancel(m)` |
| `settings([Setting(...)])` | `on_change(m, change)` on each change, `on_close(m)` |
| `work(fn, name=)` | `on_done(m, result)`, `on_progress(m, value)`, `on_error(m, "Type: message")`, `on_cancel(m)` |
| `load(fn)` | `on_done(m, resource)`: a `Resource` that is ready or failed |
| `run(argv)` (hands the terminal to a program: an editor, a pager) | `on_done(m, returncode)` (None headless) |

Other effects: `toast(message, kind, title)`, `copy(text)` (clipboard over OSC 52), `focus(path)`, `blur()`,
`push(...)`, `pop(value)`, `send(msg)` and `cancel(name)` for a running job.

`work` runs a function or generator in a thread, or an async function or async generator on the event loop. Each
`yield` calls `on_progress`. A new job with a running job's name replaces it, unless `exclusive=False`.
`load` runs a function in a thread and wraps the result, or the error, in a `Resource`.

## Timers

```python
@update.every(1, when="running")
def second(m: Clock) -> Clock:
    return m.set(seconds=m.seconds + 1)
```

The App starts the timer when `when=` turns true and stops it when it turns false. No message class is needed.

## Sub-models: `mount` and `Scope`

`update.mount` sends messages to a sub-model with its own `Update`:

```python
player_update = Update()


@player_update.key("+", help="louder", unless="muted")
def louder(p: Player) -> Player:
    return p.set(volume=p.volume + 1)


update = Update()
update.mount("player", player_update, unless="busy")  # keys reach m.player through player_update
```

`Scope(child, path)` makes the callbacks of the widgets inside it work on the sub-model at `path`. Their results
are written back at that path. `focus(...)` inside a scope is relative to it.

```python
def send(p: Page, text: str):  # works on a Page, not on Main
    return p.set(sent=(*p.sent, text), draft=Field()), focus("draft")


def page_view(p: Page):
    return col(Text(f"{len(p.sent)} sent"), Input(p.draft, on_submit=send))


def view(m: Main):
    return col(Scope(page_view(m.left), "left"), Scope(page_view(m.right), "right"), Text(m.answer))
```

The path is a field name, a dotted path (`"pages.1"`) or a tuple (`("pages", 1)`).

## Screens

`push(model, view, update=None, on_close=fn)` opens a screen above the current one, with its own model, view and
optional update. `pop(value)` closes it and calls `on_close(parent_model, value)`. Screens stack. Each screen
keeps its own focus.

```python
def answered(m: Ask, text: str):
    return m, pop(text)


def ask_view(m: Ask):
    return col(Text("Your answer:"), Input(m.reply, on_submit=answered))


def closed(m: Main, value: str) -> Main:
    return m.set(answer=value)


@update.key("f2", help="ask")
def ask(m: Main):
    return m, push(Ask(), ask_view, on_close=closed)
```

## Animation

Animated widgets ask for their next frame on their own and read the App's clock. Your model needs no frame
counter and no tick message.

```python
def view(m: Clock):
    status = row(Spinner(), Text(" running")) if m.running else Text("stopped")
    return col(Text(f"{m.seconds}s"), status, Footer())
```

`Spinner`, `Shimmer`, `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`, `Clock` and `Timer` work this way. The text
cursor of a focused field blinks: the App uses the terminal's own cursor (a blinking bar; a block in the modal
editor's normal mode) and draws a blinking cell only where it can't (headless). A custom
widget uses `frame_now(buf, fps)` from `tuitela.render.anim`. `Tween`, `ease_*`, `pulse`, `blend` and `gradient`
help with values and colors.

## Themes

Colors are theme tokens: `$primary`, `$secondary`, `$success`, `$warning`, `$error`, `$fg`, `$muted`, `$bg`,
`$surface`, `$border`. Styles are strings (`"bold $primary on $surface"`) or `Style(...)` objects.

```python
App(model, update, view, theme="nord")      # initial theme by name
Theme("mine", bg="#101010", surface="#1c1c1c", fg="#e0e0e0", muted="#808080", border="#303030",
      primary="#ff8800", secondary="#00aaff", success="#00c060", warning="#e0b000", error="#e04040")
Text(("docs", Style(link="https://example.com")))   # clickable link (OSC 8)
```

`ctrl+t` opens the theme picker with a live preview. `pick_theme()` does the same from code, `set_theme(name)`
switches directly. The color mode (truecolor, 256, 16, none) is detected; `set_color_mode` forces one. Links
pass only for `http`, `https` and `mailto`.

## App defaults

- `ctrl+t` opens the theme picker. Turn it off with `theme_key=None`.
- `q` quits when the focused widget does not take the key and no dialog is open. Turn it off with
  `quit_key=None`.
- `confirm_quit=True` asks before quitting, for `q` and ctrl+c.
- `Footer()` with no arguments shows the shortcuts active now, plus the keys of the focused widget. Every
  shortcut in it is clickable.

Other options: `border=` (default `"square"`; also `"rounded"`, `"double"`, `"heavy"`, `"ascii"`), `mouse=`, `hover=True` (mouse moves without a button), `select=True` (drag to
select text in `selectable` nodes), `init=cmd`, `hot_reload=True`, `screenshot_key="f12"`, `record="demo.cast"`,
`record_key="f11"`, `inline=True` (draw below the prompt; see `run_inline`).

## Testing

`tuitela.testing.Tester` drives the whole App without a terminal: focus, widgets, dialogs, toasts.

```python
from tuitela import App
from tuitela.testing import Tester, assert_snapshot

t = Tester(App(Todos(), update, view), (60, 16))
t.click("draft").type("buy milk").press("enter")      # click a widget by the field path of its state
assert len(t.model.todos) == 3 and "task added" in t.toasts[-1]
assert_snapshot(t.app, 60, 16, "tests/snapshots/todo.txt")
```

- `press`, `type`, `click(target)`, `scroll`, `paste`, `drag`, `hover`, `resize`, `send(msg)`.
- `t.model`, `t.screen()`, `t.focus`, `t.dialog`, `t.toasts`, `t.running`.
- `t.tick()` fires each active `@update.every` timer once. Timers do not run on their own in the Tester.
- `Tester(app, cmds=True)` runs thread cmds, `work` and `load` inline, to the end.

The pilot drives the real event loop, headless or in a terminal:

```python
async def script(pilot):
    await pilot.press("+")
    await pilot.press("+")
    await pilot.wait_for("value: 2")

final = App(Counter(), view, keys={"+": inc}).run(autopilot=script, headless=True)
```

`assert_snapshot(node_or_app, width, height, path, colors=False)` compares the frame with a file and creates it
when missing. Rewrite snapshots with `TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q`.

## Performance

- Diff rendering: only the cells that changed are written, with synchronized output.
- When a full-width band of rows moves (a scrolled `Viewport`), the terminal scrolls it with a scroll region and
  only the new rows are sent.
- `lazy(fn, *args, key=...)` reuses the subtree built last time while `args` stay equal. Use it for the items of a
  long view:

  ```python
  def log_view(m: Log):
      return Viewport(col(*(lazy(message_view, line, key=i) for i, line in enumerate(m.lines))), grow=1)
  ```

- Flood cap: when a worker or a process sends thousands of messages a second, frames are drawn at most 30 times a
  second. Input and clocks still draw at once.
- Wheel bursts are merged into one step (3 lines per notch), and plain text outside a `Viewport`'s window is
  neither laid out nor drawn.
- `TUITELA_PROFILE=1` prints per-frame times by phase (view, render, diff, write) when the app ends.
  `App(meter=True)` keeps the same meter without the report; `FrameMeter()` shows it live (frame time, fps,
  messages/s, bytes) — see `examples/stress.py`.
- Import time: `import tuitela` loads almost nothing; each name loads its module on first use. Graphics, the
  terminal widget and the editor load only when an app uses them.
- `uv run python bench.py` measures the cost per frame (`--json` for machine output).

## Widget catalog

The demo (`uv run tuitela`) shows each of these live, with its code.

**Input**

- `Input`: single-line field over a `Field`; `password=`, `mask=`, `prefix=`/`suffix=`.
- `TextArea`: multi-line text over `Field(multiline=True)`; `wrap=True` soft-wraps long lines.
- `Button`: `on_click`, `value=`, `variant=` (primary, success, warning, error).
- `Checkbox`, `Switch`: a bool and `on_change`.
- `Slider`: a number with a knob; arrows, pgup/pgdn, home/end.
- `Select`: dropdown over a `SelectState`.
- `Autocomplete`: text field with suggestions over a `Suggest`, given its items.
- `RadioGroup`: exclusive options.
- `MultiSelect`: list with checkboxes over a `MultiSelectState`.
- `Tags`: chips plus a field over a `TagsState`.
- `Calendar`: month grid over a `DateState`.
- `Form`: declarative form over a `FormState` of `FormItem`s, with validation.
- `KeyValueEditor`: editable key-value rows over a `KeyValueState`.

**Data**

- `List`: a list with a marked item; `ListState` or a plain sequence.
- `Table`: header, sort, stripes, editable cells; `TableState` or rows.
- `Tree`: expandable nodes, loaded on demand (`TreeNode(load=...)`, `file_roots`).
- `Tabs`, `ClosableTabs`: tab bars.
- `Finder`: fuzzy finder with preview over a `FinderState`.
- `JsonView`, `AstView`: trees of a JSON value and of Python source.
- `Log`: the last lines of a `LogState`, colored by level.
- `Markdown`: tables, colored code and links.

**Feedback**

- `Progress`: progress bar, with an optional gradient or stacked parts (`stack=((0.2, "$warning"),)`).
- `Spinner`: spins by itself.
- `Gauge`: half-arc gauge in braille.
- `Sparkline`, `BarChart`, `LineChart`, `BrailleCanvas`: small charts.
- `Heatmap`: GitHub-style contribution grid.
- `BigText`: big block digits and letters; `Shimmer`: text with a moving glow.
- `Diff`: line diff of two texts.
- `Paginator`, `Stepper`: page dots and step headers.
- `Timer`: countdown or stopwatch over a `TimerState`, on the App's clock.
- `Toast`, `Toasts`: notifications (usually through `toast(...)`).

**Frame**

- `Header`: title, subtitle, right side, spinner and clock.
- `Clock`: the current time, redrawn as it changes.
- `Footer`, `Help`: the active shortcuts, clickable.
- `Breadcrumbs`: clickable path.

**Dialogs**

- `confirm`, `prompt`, `choose`, `alert`, `palette`, `find`, `menu`: see the table above.
- `pick_file`, `pick_date`, `pick_color`, `pick_theme`, `settings`: pickers and settings.
- `ThemePicker`: the theme list with palettes.

**Effects**

- `Reveal`: typewriter or decoding text.
- `Logo`: big pixel letters that appear by themselves.
- `Rain`, `Snow`, `Fireworks`: ambient animations.

**Editor**

- `ModalEditor`: Vim-like editor over a `ModalEditorState`; `on_command` gets `:` commands; `wrap=True` soft-wraps long lines, `relative=True` numbers lines relative to the cursor.

**Layout**

- `row`, `col`, `Grid`, `Wrap`, `Stack`: arrange children; `grow=` shares free space.
- `Box`, `Panel`, `Padding`, `Rule`: borders, titles and spacing.
- `Align`, `Center`, `Spacer`: placement.
- `Viewport`: scrolls by itself and follows the focused widget.
- `Collapsible`: section that opens and closes.
- `SplitPane`: two panes with a draggable divider.
- `Tooltip`: a box under a child while the pointer is over it.
- `Layers`, `Overlay`, `Modal`: draw on top of other nodes.
- `Menu`: menu bar or list with submenus over a `MenuState`.
- `Scope`: a part of the view that works on a sub-model.

**Graphics**

- `Canvas`, `Plot`: free drawing and charts with axes.
- `Image`, `Bitmap`, `Pixels`: PNG/PPM images and pixel art.
- `QRCode`: QR codes in half-blocks.
- `Diagram`, `GraphView`, `SequenceView`: flow and sequence diagrams from text.
- `NodeEditor`: boxes, ports and wires you drag.

**Terminal**

- `Terminal`: a shell or any program inside a widget, over a `TerminalState` (Linux and macOS).

## Examples

```bash
uv run python examples/counter.py             # the smallest app
uv run python examples/todo.py                # list, text field, confirm, focus moves
uv run python examples/pomodoro.py            # @update.every timer, BigText, gradient Progress, Slider
uv run python examples/countdown.py           # several timers, digits or an arc, fireworks at the end
uv run python examples/explorer [folder]      # file tree, image/code/Markdown/hex preview, file actions, $EDITOR
uv run python examples/monitor                # a chart per metric: cores, memory, network, disks; process tree
uv run python -m examples.editor [file]       # modal editor: buffers, file tree, finder, project search
uv run python examples/pipeline.py            # dataflow on the node editor
uv run python examples/terminal.py            # your shell inside a panel (Linux and macOS); f12 themes
uv run python examples/mux.py                 # terminal multiplexer: splits, tabs, zoom; ctrl+b t themes
uv run python -m examples.inline [name]       # small UIs inside a plain script: confirm, lists, masks, password, progress
uv run python examples/stress.py              # every load at once: 100k rows, 20k log lines/s, 60 fps charts
uv run --group chat python -m examples.chat   # AI chat (needs OPENROUTER_API_KEY)
uv run tuitela                                # the demo: every feature, live, with its code
```

## The chat example

`examples/chat/` is a chat in the style of Claude Code, built with Pydantic AI, Pydantic AI Harness and
OpenRouter. It streams answers, shows the model's thinking, mentions files with `@`, runs `/commands`, compacts
the context and resumes saved sessions. `agent/` does not import tuitela; `ui/` talks to the agent only through
messages.

Security notes:

- The API key comes only from the `OPENROUTER_API_KEY` environment variable.
- The file and shell tools work only inside the project folder (the current directory).
- Secrets are never attached with `@`: `.env`, `*.pem`, `*.key`, `secrets*` and SSH keys are refused, as are
  files outside the project.
- Links open only for `http`, `https` and `mailto`.
- Shell commands and file writes go through the permission dialog. The default mode is `read-only`, which asks
  before every write and command; `/permissions` switches to `auto` or `full`.
- The terminal pane (f3) is your own shell. The assistant cannot see it or type in it.

## Contributing

See `CONTRIBUTING.md`.
