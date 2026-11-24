# tuitela roadmap

The library's goal: good-looking, simple to use and fast. The API draws on Textual, the performance on Ratatui, the
look on Bubble Tea and Lip Gloss; `terma`, OpenTUI and the widgets on the awesome-textualize list serve as a
reference for what to bring in.

Rules when bringing something in from elsewhere: use the library's own vocabulary (do not copy names) and, when a
similar widget already exists, extend it with an option instead of creating another one.

## Done

- **Core (Elm):** immutable `Model` with `.set()`, `update` and `view` as functions; `App(model, view, keys={...})`
  with `Update` optional; `Update` decorators (`on`, `key` with `when=`/`unless=` by field or property name,
  `every(seconds)`, `mount("field", sub_update)`); effects and dialogs with callbacks (`toast`, `confirm`, `choose`,
  `prompt`, `palette`, `alert`, `menu`, `copy`, `pick_theme`, `pick_file`, `pick_date`, `pick_color`, `settings`,
  `find`); workers (`work(fn, on_done=, on_error=, on_progress=)`, `cancel`) and `load(fn, on_done=)`; screens
  (`push(model, view, on_close=)` / `pop(value)`); `Scope(child, path)` to reuse a view on a part of the model.
- **Automatic wiring:** widgets receive their state from the model and the App wires it by identity; the App owns
  the focus (tab order follows the view, a click focuses, `focus("path")`/`blur()`); the focused widget gets keys
  before the app shortcuts; an open dropdown keeps the keys until it closes. Callbacks on the widget (`on_submit`,
  `on_click`, `on_select`, `on_change`, `on_pick`...) with `value=` for per-item actions: no lambdas needed.
- **App defaults:** `ctrl+t` themes, `q` quits when not typing, `Footer()` with no arguments shows the focused
  widget's keys and the app shortcuts, `confirm_quit=True`.
- **Widgets:** all classes, in folders (`input`, `data`, `feedback`, `frame`, `dialogs`, `effects`, `editor`),
  one per file.
  - Layout: `Row`, `Col`, `Grid`, `Wrap`, `Padding`, `Align`, `Viewport`, `SplitPane`, `Overlay`, `Modal`,
    `Collapsible`, `Tooltip`, a loading overlay on `Box`/`Panel` (`loading=`).
  - Input: `Input` (with `mask=`), `TextArea`, `Autocomplete`, `Select`, `Checkbox`, `Switch`, `Slider`,
    `RadioGroup`, `MultiSelect`, `Tags`, `Calendar`, `KeyValueEditor`, declarative `Form`, the modal (Vim-like)
    editor with registers, marks, macros and block visual.
  - Data: `List`, `Table` (sorting, marking, cell editing, draggable rows), `Tree` (children on demand, file trees
    with `file_roots`), `Log` (levels, follow), `Tabs`, `Menu`, `Finder`, `JsonView`, `AstView`, `Markdown`.
  - Feedback and effects: `Timer` (stopwatch and countdown), `Spinner`, `Progress`, `Gauge`, charts, `BigText`,
    `Logo`, `Reveal`, `Rain`, `Snow`, `Fireworks`, toasts — every animation drives itself.
  - Graphics: `Canvas`, `Image` (half blocks or kitty), `QRCode`, `Plot`, `Diagram`, `GraphView`, the node editor.
- **Look:** 13 themes with tested contrast, square borders by default, 256/16 colors and `NO_COLOR`, OSC 8 links,
  syntax highlighting for 12 languages, copy buttons on code and Markdown, hover highlight and tooltips.
- **Input and terminal:** mouse with drag, text selection, bracketed paste, dropped files, clipboard, kitty keyboard,
  focus events, full screen or inline, suspend, kitty images, an embedded terminal.
- **Performance:** frame skip, cached wrapping, windowed `Viewport`, `lazy(fn, *args, key=)` subtrees, terminal
  scroll regions when content shifts, a 30 fps cap under message floods (keys still draw at once), shared merged
  styles, lazy imports (`import tuitela` ~18 ms), `TUITELA_PROFILE=1` frame meter. Measured and rejected: mypyc
  (small or negative gain, fragile build), integer style table (conversion costs more than the diff saves).
- **Automation:** the pilot, `Tester` (runs timers and animation callbacks like the App), snapshots, asciicast
  recording, SVG/ANSI/text capture.
- **Examples:** todo, counter, pomodoro, countdown, explorer, monitor, pipeline, editor, terminal, mux, inline, chat.
- **Demo:** about 50 pages covering every widget and its options, with a fuzz test over all of them.

## Next steps

### 1. Try it for real

- Run the examples and the gallery in real terminals (kitty, WezTerm, iTerm2, GNOME Terminal, tmux): scroll
  regions, kitty keyboard and images, focus events, suspend/resume and the OSC 52 clipboard were only tested
  against escape sequences and a VT emulator.
- The chat against a real model (OpenRouter), not only the test model.

### 2. Rough edges seen during the migration

- Tab inside a `TextArea` indents, so keyboard users leave it with esc (where there is `on_cancel`) or a click;
  consider a key that always leaves (e.g. ctrl+tab or esc everywhere).
- The chat footer and a few click targets (icons, rows) still use explicit key pairs and `id=` click targets.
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

## Out of scope

PDF and video (they need large decoders), widgets that depend on external services, and Tailwind-style utility
classes (style strings already cover that).
