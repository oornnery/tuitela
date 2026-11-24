# tuitela

A pure-Python TUI framework (3.10+, no dependencies) with the Elm architecture: an immutable model, an `update`
that receives messages and a `view` that returns the widget tree.

The goals:

- **Good-looking**: themes with tokens (`$primary`, `$muted`...), rounded borders, gradients, shadows and animation.
- **Simple**: immutable state, `Update` with decorators and ready-made effects (dialogs, toasts,
  clipboard). Widget state binds to the model in one line (`update.bind("name")`).
- **Fast**: diff rendering (only the cells that changed go to the terminal), with synchronized output.

Runs on Linux, macOS and Windows 10+.

## Run

```bash
uv run tuitela                                        # gallery: every feature with a live example and its code
uv run python examples/counter.py                  # the smallest possible app
uv run python examples/todo.py                     # todo list
uv run python examples/pomodoro.py                 # big clock, animation and subscriptions
uv run python examples/countdown.py                # several timers, digits or an arc, fireworks at the end
uv run python examples/explorer.py                 # file tree, fuzzy finder, search that opens folders
uv run python examples/monitor.py                  # CPU per core, memory, disk, network and processes, live
uv run python examples/editor.py README.md         # modal (Vim-like) editor with buffers and a finder
uv run python examples/pipeline.py                 # node editor: boxes, ports and wires you drag
uv run python examples/terminal.py                 # your shell inside a panel (Linux and macOS)
uv run python examples/mux.py                      # terminal multiplexer: splits, tabs, zoom
uv run python examples/inline.py                   # prompts and a progress bar in a normal script
uv run --group chat examples/chat                  # AI chat (needs OPENROUTER_API_KEY)
uv run --group dev pytest -q                       # tests
uv run python bench.py                             # cost per frame
```

## Example

```python
from tuitela import App, Confirmed, Footer, Model, Panel, Update, center, col, confirm, markup, quit, toast


class Counter(Model):
    count: int = 0


update = Update()


@update.key("+", "up", help="add")
def inc(m: Counter):
    return m.set(count=m.count + 1), toast(f"now {m.count + 1}")


@update.key("q", help="quit")
def ask_quit(m: Counter):
    return m, confirm("Quit?", tag="quit")


@update.on(Confirmed, tag="quit")
def bye(m: Counter):
    quit()


def view(m: Counter):
    return col(
        center(Panel(markup(f"value: [bold $primary]{m.count}[/]"), title="Counter", focused=True), grow=1),
        Footer(update),
    )


App(Counter(), update, view, theme_key="ctrl+t").run()
```

`update(model, msg)` returns the new model or `(model, cmd)`. A cmd can be a plain function (runs in a
thread), an async function, an async generator (each `yield` becomes a message), an effect or a list of any of these.

## Update: decorators, `bind`, `focus` and `mount`

```python
@update.key("ctrl+s", help="save", when=lambda m: m.dirty)    # shortcut; shows up in Footer(update)
@update.on(Click, target=("items", int))                       # patterns: equality, type, tuple or function
update.bind("name")                                            # Field, Selection, TagsState... handle the keys
update.bind("city", args=lambda m: (CITIES,))                  # Suggest receives the items
update.focus("focus")                                          # tab/shift+tab and a click on the id move the Focus
update.mount(lambda m: m.list, lambda m, s: m.set(list=s), list_update)   # sub-model with its own Update
```

The first handler that matches wins; a handler that returns `None` passes the message on. Shortcuts (`key`)
come before `on` handlers. `update.help()` and `Footer(update, model=m)` show the active shortcuts.

## Effects and dialogs

```python
return m, toast("saved", "success")                    # notice that fades out on its own
return m, confirm("Delete?", danger=True, tag="delete")    # Confirmed("delete") or Cancelled("delete")
return m, choose("Format?", ["csv", "json"], tag="fmt")    # Picked("fmt", "json")
return m, prompt("Name?", tag="name")                  # Prompted("name", text)
return m, palette(["open", "save"], tag="cmd")         # palette with fuzzy search
return m, alert("Done.", title="Info")                 # Closed("alert")
return m, pick_theme()                                 # theme picker with preview
return m, pick_file(".", tag="file")                   # Picked("file", Path); only_dirs=True picks a folder
return m, pick_file(".", save=True, name="notes.txt")  # save: asks for the name and confirms before overwriting
return m, settings([Setting("md", "Markdown", m.md), Setting("mode", "Mode", m.mode, options=MODES)])
#   each change sends Changed(tag, key, value) right away; esc sends Closed(tag)
return m, pick_date(tag="day")                         # Picked("day", date)
return m, pick_color("#7aa2f7", tag="color")           # Picked("color", "#rrggbb")
return m, menu(["Open", ("Copy", "ctrl+c"), None, "Delete"], tag="ctx", at=(msg.x, msg.y))
return m, menu(["Open", ("Export", ["PNG", "SVG"])], at=(x, y))              # (label, [items]) is a submenu
return m, [copy(m.text.copy()), toast("copied")]       # clipboard (OSC 52)
```

The answers arrive as messages (`Confirmed`, `Cancelled`, `Picked`, `Prompted`, `Closed`) with the `tag` you
passed: `@update.on(Picked, tag="color")`. `send(msg)` delivers a message of your own.

## Subscriptions

```python
@dataclass(frozen=True)
class Tick: ...

App(Clock(), update, view, subscriptions=lambda m: [every(0.1, Tick())] if m.running else [])
```

The App starts and stops the timers on its own, comparing the list after each message.

## State helpers

All of them are immutable models with `handles(msg)` and `handle(msg)`, ready for `update.bind`:

```python
class Screen(Model):
    text: Field = Field(multiline=True)         # ctrl+z/ctrl+y, shift+arrows, ctrl+←/→, ctrl+a, find("x")
    items: Selection = Selection(count=10)      # ↑/↓, j/k, home/end, pgup/pgdn
    city: Suggest = Suggest(fuzzy=True)         # Autocomplete
    tags: TagsState = TagsState(tags=("python",))
    day: DateState = DateState()                # Calendar: arrows, pgup/pgdn, t (today)
    focus: Focus = Focus(("search", "items"))   # m.focus.is_on("search")
    data: Resource = Resource.loading()         # load(fn, "data") -> Loaded("data", resource)
    drag: Drag = Drag(accepts=("todo", "done"))
```

`m.text.find("study")` selects the next match; `m.text.copy()` returns the selected text.

## Components

| Group | Classes |
|---|---|
| Layout | `Row`, `Col`, `Box`, `Panel` (`dim=True`), `Grid`, `Wrap`, `Padding`, `Align`, `Center`, `Spacer`, `Rule`, `Stack`, `Viewport` (scrolls both ways), `Collapsible`, `Layers`, `Overlay` (`slide=`), `Modal` (with shadow), `SplitPane` |
| Frame | `Header` (`clock=True`), `Clock`, `Footer`, `Help` (shortcuts are clickable), `Breadcrumbs`, `Toast`, `Toasts`, `Tooltip`, `Menu`, `MenuItem` |
| Text | `Text`, `Markdown` (tables, colored code and links), `Code`, `BigText`, `Shimmer` |
| Navigation | `ListView`, `Table`, `Tabs`, `ClosableTabs`, `Tree`, `TreeNode` (`load=`), `JsonView`, `AstView`, `Select`, `Finder`, `Paginator`, `Stepper` |
| Form | `Input`, `TextArea`, `Autocomplete`, `Form` (declarative), `FormField`, `Checkbox`, `Switch`, `Slider`, `Tags`, `Button`, `RadioGroup`, `MultiSelect`, `KeyValueEditor`, `ThemePicker`, `ModalEditor` |
| Indicators and charts | `Progress`, `Sparkline`, `BarChart`, `LineChart`, `Spinner`, `Gauge`, `Heatmap`, `Calendar`, `Diff`, `Canvas`, `BrailleCanvas`, `Plot`, `QRCode`, `Image`, `Bitmap`, `Pixels`, `Diagram`, `GraphView`, `SequenceView`, `NodeEditor`, `Terminal` |
| Effects | `Reveal`, `Rain`, `Snow`, `Fireworks` |
| State | `Model`, `Field`, `Selection`, `Suggest`, `TagsState`, `DateState`, `Focus`, `Resource`, `Drag`, `SplitState`, `MenuState`, `SelectState`, `FormState`, `FinderState`, `ModalEditorState`, `NodeEditorState`, `TerminalState`, `MultiSelectState`, `KeyValueState`, `KeyValueRow`, `Stopwatch`, `Countdown` |
| Animation | `Tween`, `linear`, `ease_in`, `ease_out`, `ease_in_out`, `bounce`, `pulse`, `blend`, `gradient`, `approach` |

Menu bar and a table from data:

```python
bar: MenuState = MenuState(items=[("File", ["New", ("Save", "ctrl+s")]), ("Help", ["About"])],
                           horizontal=True, id="bar")          # in the model
Menu(m.bar)                                                    # in the view; the open submenu floats on top
item = m.bar.picked(ev)                                        # in update, before update.bind("bar")

Table.from_records([{"name": "ana", "age": 31}])               # dicts or dataclasses; numbers right-aligned
Table.from_csv(Path("data.csv"), align=("left", "right"))      # or the CSV text
```

Workers, automation and recording:

```python
return m, work(build_index, name="index")          # background job: WorkProgress, WorkDone, WorkFailed
return m, cancel("index")                          # WorkCancelled("index")

async def script(pilot):                           # drive the real app: workflows and pytest
    await pilot.press("a"); await pilot.type("buy milk"); await pilot.press("enter")
    await pilot.click(("todos", 0)); await pilot.wait_for("1/3")
    pilot.screenshot("todo.svg")                   # .svg, .ans (ANSI) or plain text

App(model, update, view).run(autopilot=script, headless=True)   # no terminal needed
App(model, update, view, record="demo.cast").run()              # asciicast: asciinema play demo.cast
App(model, update, view, record_key="f11").run()                # f11 starts and stops a recording
```

Every widget is a class. `row`, `col`, `box`, `center`, `spacer`, `layers` and `spinner` are lowercase aliases,
so the view has less noise.

## Your own widget

Subclass `Component` and return the tree from `build()`:

```python
class Stat(Component):
    def __init__(self, title: str, value: str, **layout):
        super().__init__(**layout)
        self.title, self.value = title, value

    def build(self):
        return Panel(Text(self.value, style="bold $primary"), title=self.title)
```

## Themes, colors and links

```python
App(model, update, view, theme="nord", theme_key="ctrl+t")     # initial theme and picker with preview
send(SetTheme("gruvbox"))                                      # switch directly
Theme("mine", bg="#101010", surface="#1c1c1c", fg="#e0e0e0", muted="#808080", border="#303030",
      primary="#ff8800", secondary="#00aaff", success="#00c060", warning="#e0b000", error="#e04040")
Style(fg="$error", strike=True) | "italic"                     # styles with tokens; "bold $primary on $surface"
Text(("docs", Style(link="https://example.com")))              # clickable link (OSC 8)
color_mode()                                                   # "truecolor", "256", "16" or "none"
```

The color mode is detected from the terminal; `set_color_mode("256")` forces another one. Links in `Markdown`
(`[text](https://...)`) become clickable too; only `http`, `https` and `mailto` pass (`safe_link`).

## Drag and drop

```python
@update.on((Click, MouseMove, Release))
def drag(m, msg):
    if not m.drag.handles(msg):
        return None
    d = m.drag.handle(msg)
    lists = move_between({"todo": m.todo, "done": m.done}, *d.dropped) if d.dropped else {}
    return m.set(drag=d, **lists)
```

In the view: `ListView(m.todo, drag=m.drag, id="todo")`, `Tabs(tabs, drag=...)` (reorder with `reorder`) and
`layers(screen, drag_ghost(m.drag, "moving"))`. Files dragged from the file manager onto the terminal
arrive as `Paste`; `dropped_paths(msg.text)` returns the paths.

## Tests

```python
from tuitela.testing import Tester, assert_snapshot, press

m = press(update, Model(), "a", *"milk", "enter")            # just the update
t = Tester(App(Model(), update, view))                       # the whole App: dialogs, toasts, send
t.press("q").press("left", "enter"); assert not t.running
t.click("save"); assert "saved" in t.toasts[-1]
assert_snapshot(view(m), 60, 12, "tests/snapshots/todo.txt", colors=True)
```

To rewrite the snapshots, run `TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest`.

## More

```python
form: FormState = FormState((FormItem("email", "E-mail", required=True),        # declarative form
                             FormItem("plan", "Plan", "choice", options=("free", "pro"))), id="signup")
update.bind("form");  values = m.form.submitted(msg)                            # dict when a valid submit

return m, find(paths, tag="open", preview=lambda p: Code(read(p)))             # fuzzy finder dialog
Panel(Text(notes), selectable=True)        # with App(select=True): drag to select, copied on release
Header("app", clock=True)                  # the app redraws when the time changes
run_inline(Pick(), update, view)           # draw below the prompt, no full screen; returns the final model
return m, m.term.start()                   # TerminalState: a shell in a widget (Linux and macOS)
```

## Development tools

- `App(..., hot_reload=True)` reloads `view` and `update` when the file changes, without losing the model.
- `App(..., screenshot_key="f12")` saves an SVG of the screen; `tuitela.render.export.to_svg(buffer)` does the same directly.
- `uv run python bench.py` measures the cost per frame (`--json` to compare).

## Example chat

`examples/chat/` is a Claude Code style chat, built with Pydantic AI, Pydantic AI Harness and OpenRouter:

- streaming answers, with the model's thinking collapsed per answer; a header with mode, model and tokens, and a
  side panel with the context used, cost, files read and tools called;
- the raw content of any message and a copy button next to each answer; drag to select text;
- `/compact` summarizes the conversation to free context; `/settings` (f2) turns parts of the screen on and off;
- `@file` to mention files and `/commands` (`/model` lists every model from the API);
- harness tools: `FileSystem`, `Shell`, `AskUser` and `CurrentTime`, plus DuckDuckGo search;
- permissions: `/permissions` picks between `read-only`, `auto` and `full`;
- history: `↑`/`↓` brings back earlier prompts, and `/resume` resumes conversations saved in `~/.local/state/tuitela-chat`.

`agent/` does not import tuitela, and `ui/` talks to the agent only through messages.
