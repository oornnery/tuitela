# App

The App pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code behind it.

[Back to the gallery](README.md) · [Basics](basics.md) · [Input](input.md) · [Data](data.md) · [Visual](visual.md) · **App**

## Dialogs

Dialogs: alert, confirm, choose, prompt, find (also as a command palette) and toast (placed with `App(toasts=)`,
with the time left with `toast_bar=True`), all with callbacks.

![Dialogs](images/pages/app-dialogs.gif)

```python
return m, fx.confirm("Delete?", danger=True, on_yes=delete, on_no=keep)  # delete(m)
return m, fx.choose("Go on?", ["Save", "Discard"], on_pick=went)  # went(m, option)
return m, fx.prompt("Name?", text=m.name, on_submit=rename)  # rename(m, text)
return m, fx.find((ListGroup("Docs"), *docs), preview=show, on_pick=open_file)
return m, fx.toast("3 files", "success", "Saved", subtitle="ctrl+z undoes")  # boxed
App(m, update, view, toasts="top-right", toast_bar=True)   # where they go; time left
```

Names in the sample: `App`, `ListGroup`.

The whole page: [tuitela/demo/pages/app/dialogs.py](../tuitela/demo/pages/app/dialogs.py).

## Settings

Settings: the `settings` dialog, switches and choices applied live while it is open.

![Settings](images/pages/app-settings.gif)

```python
items = [Setting("wrap", "Wrap long lines", m.wrap),
         Setting("density", "Density", m.density, options=("compact", "roomy")),
         Setting("indent", "Indent", m.indent, minimum=0, maximum=8, increment=2)]
return m, fx.settings(items, on_change=changed, on_close=closed)
def changed(m, change): return m.set(**{change.key: change.value})
```

Names in the sample: `Setting`, `Wrap`.

The whole page: [tuitela/demo/pages/app/settings.py](../tuitela/demo/pages/app/settings.py).

## Screens

Screens: push(model, view, update, on_close=) opens a screen above, pop(value) closes it with an answer; with
`modal=True` the screen is a dialog in a `Modal`.

![Screens](images/pages/app-screens.gif)

```python
return m, fx.push(Rename(Field(m.name)), rename_view, rename_update, on_close=renamed)
def save(r): return r, fx.pop(r.name.value)  # renamed(m, value) runs below
def cancel(r): return r, fx.pop(None)        # screens stack: push again from there
return m, fx.push(Rename(), dialog, on_close=renamed, modal=True)  # esc closes it
def dialog(r): return Modal(Input(r.name, on_submit=save), title="Rename")
```

Names in the sample: `Field`, `Input`, `Modal`.

The whole page: [tuitela/demo/pages/app/screens.py](../tuitela/demo/pages/app/screens.py).

## Sub-models

Sub-models: `update.mount(path, sub_update)` sends keys to a part of the model, and `Scope(child, path)` makes the
widgets inside it work on that part. Two note pads share one view and one handler; the player has its own keys.

![Sub-models](images/pages/app-sub-models.gif)

```python
player = Update()                       # handlers get a Player, not the whole model
@player.key("pgup", help="louder", unless="muted")
def louder(p): return p.set(volume=p.volume + 1)
update.mount("player", player)        # its keys, timers and footer hints on m.player
Scope(pad(m.left), "left")              # the widgets inside work on m.left
def send(p, text): return p.set(sent=(*p.sent, text))     # p is a Pad, not the model
```

Names in the sample: `Scope`, `Update`.

The whole page: [tuitela/demo/pages/app/scope.py](../tuitela/demo/pages/app/scope.py).

## Layers

Layers: nodes drawn one over the other. A card placed with Align (a margin from the edges, a backdrop that darkens
the page), a Modal with no shadow, a key menu (Help in rows inside a titled Panel), the Toasts stack drawn by hand
in a place that changes with a key (the places of `App(toasts=)`) and the ThemePicker as a layer of the page.

![Layers](images/pages/app-layers.gif)

```python
Layers(page, Align(Toasts(items, bar=True), "right", "bottom", margin=(1, 2)))
Align(card, "right", "top", margin=(1, 2), backdrop=True)     # darkens what is under
Modal(Text("saved"), title="Done", width=44, shadow=False)    # a window in the middle
ThemePicker(m.row, active=look.theme.name)     # what fx.pick_theme() opens
Align(Panel(Help(pairs, rows=True), title="Space"), "left", "bottom")    # a key menu
Toast("3 files written", "success", "Saved", subtitle="ctrl+z undoes")
```

Names in the sample: `Align`, `Help`, `Layers`, `Modal`, `Panel`, `Text`, `ThemePicker`, `Toast`, `Toasts`.

The whole page: [tuitela/demo/pages/app/layers.py](../tuitela/demo/pages/app/layers.py).

## Drag and drop

Drag and drop: kanban with Drag and List(drag=...), reorderable tabs and files dropped on the terminal.

![Drag and drop](images/pages/app-drag-and-drop.gif)

```python
drag = Drag(accepts=("todo", "done"))     List(m.todo, drag=m.drag, id="todo")
d = m.drag.handle(msg); m.set(drag=d, **move_between(lists, *d.dropped))
Layers(screen, drag_ghost(m.drag, "moving"))     dropped_paths(paste.text)
```

Names in the sample: `Drag`, `drag_ghost`, `dropped_paths`, `Layers`, `List`, `move_between`.

The whole page: [tuitela/demo/pages/app/dragdrop.py](../tuitela/demo/pages/app/dragdrop.py).

## Selection

Text selection: drag inside a panel to select its text; it is copied when you release (App(select=True)).

![Selection](images/pages/app-selection.gif)

```python
App(model, update, view, select=True)               # turns mouse selection on
Panel(text, title="notes", selectable=True)      # the selection stays in this panel
Viewport(lines, m.scroll, selectable=True)          # selectable text that scrolls
area_text(app._last, rect)                          # plain text of a whole area
```

Names in the sample: `App`, `Panel`, `Viewport`.

The whole page: [tuitela/demo/pages/app/selection.py](../tuitela/demo/pages/app/selection.py).

## Async data

Async data: work(fn, on_done=, on_error=) runs the fetch in a thread; the state says loading, ready or failed.

![Async data](images/pages/app-async-data.gif)

```python
return m.set(loading=True), fx.work(fetch, on_done=loaded, on_error=failed)  # thread
def loaded(m, langs): return m.set(loading=False, shown=langs)
def failed(m, error): return m.set(loading=False, error=error)  # "Type: message"
Panel(List(m.shown), loading=m.loading)       # no on_error: a toast shows the error
```

Names in the sample: `List`, `Panel`.

The whole page: [tuitela/demo/pages/app/loading.py](../tuitela/demo/pages/app/loading.py).

## Loading

Loading: `loading=` on a Box or Panel fades its content under a spinner that turns by itself.

![Loading](images/pages/app-loading.gif)

```python
Panel(rows, title="Orders", loading=m.busy)            # True: spinner only
Panel(rows, title="Orders", loading="fetching…")       # with a label
Box(rows, border=True, loading=True)                   # any Box
```

Names in the sample: `Box`, `Panel`.

The whole page: [tuitela/demo/pages/app/overlay.py](../tuitela/demo/pages/app/overlay.py).

## Workers

Workers: background jobs with progress, errors and cancel. They keep running while you visit other pages.

![Workers](images/pages/app-workers.gif)

```python
return m, fx.work(download, name="download", on_progress=step,  # each yield
               on_done=done, on_error=failed, on_cancel=stopped)
def step(m, value): ...        def failed(m, error): ...    # "Type: message"
return m, fx.cancel("download")  # on_cancel runs; the same name again replaces it
```

Names in the sample: .

The whole page: [tuitela/demo/pages/app/workers.py](../tuitela/demo/pages/app/workers.py).

## Terminal

Terminal: your shell in a panel. Every key goes to the shell; f6 goes back to the menu.

![Terminal](images/terminal-demo.gif)

```python
class M(Model):
    term: TerminalState = TerminalState(escape=("f6",))  # f6 never reaches the shell

return m, m.term.start()                                  # spawning is a cmd
Panel(Terminal(m.term, on_exit=ended, on_title=renamed), grow=1)
def ended(m, status): ...                   # status None: it could not start
```

Names in the sample: `Model`, `Panel`, `Terminal`, `TerminalState`.

The whole page: [tuitela/demo/pages/app/terminal.py](../tuitela/demo/pages/app/terminal.py).

## Tools

Tools: what the app gives you around the widgets: capture, recording, the frame meter, automation, inline mode.

![Tools](images/pages/app-tools.gif)

```python
App(m, update, view, keys=AppKeys(screenshot="f12", record="f11"), select=True).run()
App(m, update, view).run(autopilot=script, headless=True)   # async def script(pilot)
await pilot.press("a"); await pilot.click("save"); await pilot.wait_for("saved")
pilot.screenshot("shot.svg")           save_frame(buffer, "shot.ans")
choice = run_inline(Pick(), update, view).chosen    # below the prompt, no full screen
look.set(border="rounded")             Header("app", clock=True)
App(m, update, view, meter=True)       FrameMeter(seconds=2)   # ms a frame, fps, kB/s
```

Names in the sample: `App`, `AppKeys`, `FrameMeter`, `Header`, `run_inline`, `save_frame`.

The whole page: [tuitela/demo/pages/app/tools.py](../tuitela/demo/pages/app/tools.py).

## Shell

Shell: the frame of a desktop-like app. A menu bar on top; a sidebar with the name, grouped places and items pinned
at its bottom, which folds to icons; over the page, a toolbar with fold, back, forward, the path and a search field.

![Shell](images/pages/app-shell.gif)

```python
Dock(Col(toolbar, page, gap=1), top=bar, left=sidebar if m.open else rail, gap=1)
bar = Menu((("File", ("Settings",)), ("Go", ("Home",))), horizontal=True, on_pick=run)
sidebar = Col(name, Rule(), *places, Spacer(), *pinned)         # pinned at the bottom
rail = Col(mark, Rule(), Col(*icons, gap=1), Spacer(), *pinned)
icon = Clickable(Text("▄███▄\n██▀██"), on_click=open_place, value="Home", tip="Home")
toolbar = Row(fold, back, forward, path, Spacer(), find, gap=1)
path = Breadcrumbs(("Acme", m.place), on_pick=to_part)          # each part is a link
find = Input(m.query, prefix="⌕ ", placeholder="Search…", suffix="ctrl+k", width=26)
@update.key("ctrl+k", help="search", keep=True)    # kept while a field has the focus
def focus_search(m): return m, fx.focus("query")
```

Names in the sample: `Breadcrumbs`, `Clickable`, `Col`, `Dock`, `Input`, `Menu`, `Row`, `Rule`, `Spacer`, `Text`.

The whole page: [tuitela/demo/pages/app/shell.py](../tuitela/demo/pages/app/shell.py).

## Layouts

Layouts: eight ways to arrange a whole screen (←/→ changes it). Each one says what it does without room: n draws
it in 44 columns, where most show one pane at a time.

![Layouts](images/pages/app-layouts.gif)

```python
# wide: panes side by side. narrow: one at a time, a tab for each
Fit({0: Tabs(("list", "open"), m.pane, body=(items, detail)[m.pane], on_change=show),
     70: wide})
Dock(page, top=bar, left=places, bottom=Footer())                       # Sidebar
Row(Col(items, grow=1), Col(detail, grow=2), gap=1)                     # Detail
SplitPane(files, SplitPane(editor, shell, vertical=True), ratio=0.25)   # Workbench
Col(Grid(*tiles, columns=3, gap=1), Grid(*charts, min_cell=36, gap=1))  # Dashboard
Dock(Viewport(messages, anchor="bottom"), bottom=Input(m.draft))        # Chat
Row(todo, doing, done, gap=1)                                           # Board
Center(Col(Stepper(names, m.step), form, gap=1, width=48))              # Steps
Center(Box(text, width=48))                                             # Reading
```

Names in the sample: `Box`, `Center`, `Col`, `Dock`, `Fit`, `Footer`, `Grid`, `Input`, `Row`, `SplitPane`, `Stepper`, `Tabs`, `Viewport`.

The whole page: [tuitela/demo/pages/app/layouts.py](../tuitela/demo/pages/app/layouts.py).

## Themes

Themes: the palettes that ship with the library and the picker with preview; the App's own keys (AppKeys),
the keys panel (?) and the command palette (ctrl+p) among them.

![Themes](images/pages/app-themes.gif)

```python
App(model, update, view, theme="nord", keys=AppKeys(theme="ctrl+t"))
AppKeys(help="?", palette="ctrl+p")   # defaults: every key, grouped; run one by name
return m, fx.pick_theme(on_pick=chosen)  # previews while moving; chosen(m, name)
Theme("mine", bg="#101010", primary="#ff8800", ...)
look.colors        # "truecolor", "256", "16" or "none"; look.set(colors="256")
```

Names in the sample: `App`, `AppKeys`, `Theme`.

The whole page: [tuitela/demo/pages/app/themes.py](../tuitela/demo/pages/app/themes.py).

## Live log

Live log: an @update.every timer that only runs while the page is open and not paused, and a Log that follows
the end.

![Live log](images/pages/app-live-log.gif)

```python
@update.every(0.4, unless="paused")          # runs only while the page is open
def new_line(m): return m.set(log=m.log.write("saved", level="success"))
Log(m.log, timestamps=True)      # ↑/↓, pgup/pgdn, wheel; end follows the end again
```

Names in the sample: `Log`.

The whole page: [tuitela/demo/pages/app/log.py](../tuitela/demo/pages/app/log.py).

## Events

Events: keys, clicks and scrolling arrive as messages; the page keeps the latest in its state.

![Events](images/pages/app-events.gif)

```python
@update.on((Key, Click, Scroll))       # any of them: record it in the state
def record(s, msg):
    if isinstance(msg, Key) and msg.name == "esc":
        return None        # None: the message moves on (here: back to the menu)
    return s.set(events=(*s.events, describe(msg))[-14:])
```

Names in the sample: `Click`, `Key`, `Scroll`.

The whole page: [tuitela/demo/pages/app/events.py](../tuitela/demo/pages/app/events.py).
