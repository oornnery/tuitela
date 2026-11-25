# App

The App pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code behind it.

[Back to the gallery](README.md) · [Basics](basics.md) · [Input](input.md) · [Data](data.md) · [Visual](visual.md) · **App**

## Dialogs

Dialogs: alert, confirm, choose, prompt, find (also as a command palette) and toast, all with callbacks.

![Dialogs](images/pages/app-dialogs.gif)

```python
return m, confirm("Delete?", danger=True, on_yes=delete, on_no=keep)    # delete(m)
return m, choose("Go on?", ["Save", "Discard"], on_pick=went)    # went(m, option)
return m, prompt("Name?", text=m.name, on_submit=rename)        # rename(m, text)
return m, find(files, preview=show, on_pick=open_file)     # boxed=True: two boxes
return m, toast("3 files", "success", "Saved", subtitle="ctrl+z undoes")   # in a box
```

Names in the sample: `choose`, `confirm`, `find`, `prompt`, `toast`.

The whole page: [tuitela/demo/pages/app/dialogs.py](../tuitela/demo/pages/app/dialogs.py).

## Settings

Settings: the `settings` dialog, switches and choices applied live while it is open.

![Settings](images/pages/app-settings.gif)

```python
items = [Setting("wrap", "Wrap long lines", m.wrap),
         Setting("density", "Density", m.density, options=("compact", "roomy"))]
return m, settings(items, on_change=changed, on_close=closed)
def changed(m, change): return m.set(**{change.key: change.value})
```

Names in the sample: `Setting`, `settings`, `Wrap`.

The whole page: [tuitela/demo/pages/app/settings.py](../tuitela/demo/pages/app/settings.py).

## Screens

Screens: push(model, view, update, on_close=) opens a screen above, pop(value) closes it with an answer; with
`modal=True` the screen is a dialog in a `Modal`.

![Screens](images/pages/app-screens.gif)

```python
return m, push(Rename(Field(m.name)), rename_view, rename_update, on_close=renamed)
def save(r): return r, pop(r.name.value)       # renamed(m, value) runs below
def cancel(r): return r, pop(None)             # screens stack: push again from there
return m, push(Rename(), dialog, on_close=renamed, modal=True)    # esc closes it
def dialog(r): return Modal(Input(r.name, on_submit=save), title="Rename")
```

Names in the sample: `Field`, `Input`, `Modal`, `pop`, `push`.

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
in a corner and the ThemePicker as a layer of the page.

![Layers](images/pages/app-layers.gif)

```python
Layers(page, Align(Toasts(items, width=34), "right", "bottom", margin=(1, 2)))
Align(card, "right", "top", margin=(1, 2), backdrop=True)     # darkens what is under
Modal(Text("saved"), title="Done", width=44, shadow=False)    # a window in the middle
ThemePicker(m.row, active=current_theme().name)     # what pick_theme() opens
Align(Panel(Help(pairs, rows=True), title="Space"), "left", "bottom")    # a key menu
Toast("3 files written", "success", "Saved", subtitle="ctrl+z undoes")
```

Names in the sample: `Align`, `current_theme`, `Help`, `Layers`, `Modal`, `Panel`, `Text`, `ThemePicker`, `Toast`, `Toasts`.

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

Names in the sample: `App`, `area_text`, `Panel`, `Viewport`.

The whole page: [tuitela/demo/pages/app/selection.py](../tuitela/demo/pages/app/selection.py).

## Async data

Async data: work(fn, on_done=, on_error=) runs the fetch in a thread; the state says loading, ready or failed.

![Async data](images/pages/app-async-data.gif)

```python
return m.set(loading=True), work(fetch, on_done=loaded, on_error=failed)  # a thread
def loaded(m, langs): return m.set(loading=False, shown=langs)
def failed(m, error): return m.set(loading=False, error=error)  # "Type: message"
Panel(List(m.shown), loading=m.loading)       # no on_error: a toast shows the error
```

Names in the sample: `List`, `Panel`, `work`.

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
return m, work(download, name="download", on_progress=step,  # each yield
               on_done=done, on_error=failed, on_cancel=stopped)
def step(m, value): ...        def failed(m, error): ...    # "Type: message"
return m, cancel("download")   # on_cancel runs; the same name again replaces the job
```

Names in the sample: `cancel`, `work`.

The whole page: [tuitela/demo/pages/app/workers.py](../tuitela/demo/pages/app/workers.py).

## Terminal

Terminal: your shell in a panel (POSIX). Every key goes to the shell; f6 goes back to the menu.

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
App(m, update, view, screenshot_key="f12", record_key="f11", select=True).run()
App(m, update, view).run(autopilot=script, headless=True)   # async def script(pilot)
await pilot.press("a"); await pilot.click("save"); await pilot.wait_for("saved")
pilot.screenshot("shot.svg")           save_frame(buffer, "shot.ans")
choice = run_inline(Pick(), update, view).chosen    # below the prompt, no full screen
set_border("rounded")                  Header("app", clock=True)
App(m, update, view, meter=True)       FrameMeter(seconds=2)   # ms a frame, fps, kB/s
```

Names in the sample: `App`, `FrameMeter`, `Header`, `run_inline`, `save_frame`, `set_border`.

The whole page: [tuitela/demo/pages/app/tools.py](../tuitela/demo/pages/app/tools.py).

## Themes

Themes: the palettes that ship with the library and the picker with preview.

![Themes](images/pages/app-themes.gif)

```python
App(model, update, view, theme="nord", theme_key="ctrl+t")
return m, pick_theme(on_pick=chosen)    # previews while moving; chosen(m, name)
Theme("mine", bg="#101010", primary="#ff8800", ...)
color_mode()        # "truecolor", "256", "16" or "none"; set_color_mode("256")
```

Names in the sample: `App`, `color_mode`, `pick_theme`, `Theme`.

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
