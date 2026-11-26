# tuitela roadmap

The library's goal: good-looking, simple to use and fast. The API draws on Textual, the performance on Ratatui, the
look on Bubble Tea and Lip Gloss; `terma`, OpenTUI and the widgets on the awesome-textualize list serve as a
reference for what to bring in.

Rules when bringing something in from elsewhere: use the library's own vocabulary (do not copy names) and, when a
similar widget already exists, extend it with an option instead of creating another one.

## Done

- **Core (Elm):** immutable `Model` with `.set()`, `update` and `view` as functions; `App(model, update, view)`,
  `App(model, {keys}, view)` or `App(model, view)`; `Update` decorators (`on`, `key` with `when=`/`unless=` by field
  or property name, `every(seconds)`, `fallback`); `update.mount(path, sub_update)` runs a sub-model fully (keys,
  footer, timers, callbacks of its cmds), with paths that can be functions of the model; effects and dialogs with
  callbacks (`toast`, `confirm`, `choose`, `prompt`, `alert`, `find`, `menu`, `copy`, `pick_theme`, `pick_file`,
  `pick_date`, `pick_color`, `settings`, `run`); workers (`fx.work(fn, on_done=, on_error=, on_progress=)`, `cancel`;
  a job without `on_error` shows its error in a toast); screens (`fx.push(model, view, on_close=)` / `fx.pop(value)`,
  `modal=True` for your own dialogs); `Scope(child, path)` to reuse a view on a part of the model.
- **Automatic wiring:** widgets receive their state from the model and the App wires it by identity; the App owns
  the focus (tab order follows the view, a click focuses, `fx.focus("path")`, `fx.focus(None)`, `fx.focus_back()`); the
  focused widget gets keys before the app shortcuts; an open dropdown keeps the keys until it closes. Callbacks on
  the widget (`on_submit`, `on_click`, `on_pick`, `on_change`...) with `value=` for per-item actions:
  no lambdas needed. `focusable=False` on any widget, `Clickable(node, on_click=, tip=)` for any node.
- **App defaults:** `ctrl+t` themes, `q` and `ctrl+c` quit (`keys=AppKeys(...)`) when no widget or shortcut takes them,
  `confirm_quit=fn(model)` asks before quitting, `Resize` before the first frame, `Footer()` with no arguments shows
  the active shortcuts and the focused widget's keys.
- **Widgets:** all classes, in folders (`input`, `data`, `feedback`, `frame`, `dialogs`, `effects`, `editor`).
  - Layout: `Row`, `Col`, `Grid` (column sizes, spans, `min_cell`), `Wrap`, `Stack`, `Dock`, `Fit`, `Align` (also
    floating in `Layers`, with `slide=`), `Box`, `Panel`, `Viewport`, `SplitPane`, `Modal`, `Collapsible`,
    `Tooltip`, a loading overlay on `Box`/`Panel` (`loading=`).
  - Input: `Input` (with `mask=`), `TextArea`, `Autocomplete`, `Select`, `Checkbox`, `Switch`, `Slider`,
    `RadioGroup`, `Tags`, `Calendar`, `KeyValueEditor`, declarative `Form`, the modal (Vim-like) editor with
    registers, marks, macros, block visual and soft wrap.
  - Data: `List` (`multi=True` for checkboxes), `Table` (sorting, marking, cell editing, draggable rows), `Tree`
    (children on demand, `on_move`, adapters `file_roots`, `json_tree`, `ast_tree`), `Log` (levels, follow), `Tabs`
    (`on_close` for closable tabs), `Menu`, `Finder`, `Markdown`.
  - Feedback and effects: `Timer` (stopwatch and countdown), `Spinner`, `Progress`, `Gauge`, charts, `BigText`,
    `Logo`, `Reveal`, `Rain`, `Snow`, `Fireworks`, toasts — every animation drives itself.
  - Graphics: `Canvas`, `Image` (half blocks or kitty), `QRCode`, `Plot`, `Diagram`, `GraphView`, the node editor.
- **Dialogs:** every built-in dialog is a modal pushed screen with real widgets (hover, wheel and paste work in it,
  dialogs stack); `find` with a note column replaces the old palette.
- **Look:** 13 themes with tested contrast, square borders by default, 256/16 colors and `NO_COLOR`, OSC 8 links,
  syntax highlighting for 12 languages, copy buttons on code and Markdown, hover highlight and tooltips.
- **Input and terminal:** mouse with drag, text selection, bracketed paste, dropped files, clipboard, kitty keyboard,
  focus events, full screen or inline, suspend, kitty images, an embedded terminal.
- **Performance:** diff rendering with synchronized output, terminal scroll regions when content shifts, a 30 fps
  cap under message floods (keys still draw at once), merged wheel bursts, shared merged styles, lazy imports
  (`import tuitela` ~18 ms), `TUITELA_PROFILE=1` frame meter. Large data: `each(items, fn)` and `lazy(fn, ...)`
  reuse unchanged subtrees; `Tree`, `List`, `Table` and `Log` draw only the visible rows (Tree keeps its rows between
  frames); `Viewport` measures its content once per frame and draws only its window; Markdown is parsed by block and
  cached; the modal editor and `TextArea` keep a line index and read only the lines on screen; with `hover=True` a
  mouse move redraws only when a widget on screen reads the pointer. Measured and rejected: an integer style
  table (conversion costs more than the diff saves). mypyc: see "Compiled wheels" below.
- **Fixes from the last review round:** callbacks bound to their screen and `Scope`, double `pop`, inline keys,
  cancel before start, timers, one frame per key burst (`Tester.batch`), escape injection in terminal output, chat
  secrets, split key reads, previews off the UI thread, chart gaps for NaN, field limits, stale drags, missing
  snapshots fail; in the final QA: Markdown list items keep their continuation lines, a squeezed `Button` keeps its
  brackets, an empty title draws a plain border, `prompt` no longer repeats the question as its title, `choose`
  widens to fit its buttons, a `Header`'s right side never touches the title.
- **Automation:** the pilot, `Tester` (runs timers and animation callbacks like the App), snapshots, asciicast
  recording, SVG/ANSI/text capture.
- **Examples:** todo, counter, pomodoro, countdown, explorer, monitor, pipeline, editor, terminal, mux, inline,
  stress, chat.
- **Demo:** 49 pages covering every widget and its options, with a fuzz test over all of them; at 80x24 the menu
  keeps its names readable and pages leave out their code box.

## Next steps

### 1. Try it for real

- Run the examples and the gallery in real terminals (kitty, WezTerm, iTerm2, GNOME Terminal): scroll regions,
  kitty keyboard and images, focus events, suspend/resume and the OSC 52 clipboard were tested in tmux and against
  escape sequences and a VT emulator only.
- The chat against a real model (OpenRouter), not only the test model.

### 2. Known limits

- Explorer: a burst of arrow keys still builds one frame per key, because `Tree(on_move=...)` changes the model
  (the preview job) on every step.
- `Field` copies its text on each keystroke: typing in a huge file costs more per key (a rope or piece table would
  fix it). Undo keeps whole copies, so its depth costs memory on big files.
- One huge line with `wrap=True` is wrapped as a whole on each frame.
- `fx.focus_back()` remembers one focus for the whole App, not one per screen.
- The editor's quit asks with three choices (save all, quit, cancel), so it does not go through `confirm_quit`.
- The theme and color dialogs read some keys in their update instead of through widgets.
- `Tooltip(show=None)` asks for a frame on every pointer move to know whether it is hovered.
- The footer keeps listing shortcuts that a focused text field types instead (they stay clickable).
- Tab inside a `TextArea` indents, so keyboard users leave it with esc (where there is `on_cancel`) or a click.
- `lazy` slots are module-wide; per-App slots if two Apps run in one process.

### 3. Recorded tours (autopilot + recording)

What works today: `App.run(autopilot=script, headless=True)` with a `Pilot` that types, presses, pastes, clicks,
hovers, drags, scrolls, waits for text and saves screenshots (SVG, ANSI, text), while `record="tour.cast"` writes an
asciicast of the whole run. What is missing to make a tour you can publish:

- Pacing: a script runs as fast as the app answers, so the recording is instant. Add a human pace (a delay per typed
  character, a pause after each step) that only applies while recording.
- A visible pointer: clicks, hovers and drags leave no trace in the recording; draw a pointer and a click ripple.
- Key captions: show the keys pressed in a corner (optional), so a viewer can follow along.
- Export: GIF or video from the asciicast (through an external tool when present, never a required dependency).
- A tour file: the steps as plain data (type, press, click "target", wait for "text", screenshot "name") that a
  command runs, e.g. `uv run tuitela tour docs/tours/todo.toml`, so docs can be regenerated.

### 4. Windows

- The terminal driver and the embedded terminal on Windows.

### 5. Compiled wheels (mypyc)

Measured on 2026-11-24 with mypy 2.4.1 and Python 3.12, best of five runs; not adopted yet. The package stays
pure Python until this is decided.

| Scenario (ms per frame) | Pure | `buffer`, `text`, `geometry` | plus `node` |
|---|---|---|---|
| table, 5000 rows | 2.13 | 1.52 | 1.53 |
| form, 24 fields | 2.35 | 1.73 | 1.46 |
| wrapped text | 0.50 | 0.30 | 0.23 |
| viewport, 550 messages | 9.56 | 8.96 | 6.49 |
| 50 rows, all change | 4.00 | 2.64 | 2.09 |
| 2000 rows, all change | 35.2 | 32.7 | 21.1 |
| 2000 rows with `each`, one changes | 6.97 | 5.92 | 5.72 |

- **Three modules work.** `render/buffer.py`, `render/text.py` and `render/geometry.py` compile as they are and pass
  every test, after one change: `CellStyle` must be `tuple[Any, ...]`. With its four typed fields mypyc unpacks the
  tuple and builds a new one for every cell, so cells stop sharing styles and `Buffer.put` gets 4.6 times slower
  (the first measurement, which showed text three times slower, hit this).
- **`render/node.py` does not work yet.** It is faster, but 21 tests fail and it needs: `mypy_extensions` at run
  time (a dependency) to let interpreted classes subclass `Node` and `Widget`; class-level defaults declared as
  `ClassVar`; every `super().__init__(style, **layout)` written as `Base.__init__(self, ...)` (mypyc passes the
  dictionary in place of an argument); `Viewport` with one parent instead of two; and `copy()` of a subclass that
  adds attributes (`Canvas`) loses them. `render/style.py` compiled breaks `deepcopy` of its frozen dataclass.
- **`layout/box.py` and `layout/stack.py` add nothing** over `node`.
- **What adopting it costs:** a wheel for each system and Python version next to the pure one, a build matrix in
  the publish workflow, and a less exact `CellStyle` type.

## Out of scope

PDF and video (they need large decoders), widgets that depend on external services, and Tailwind-style utility
classes (style strings already cover that).
