# tuitela roadmap

The library's goal: good-looking, simple to use and fast. The API draws on Textual, the performance on Ratatui, the
look on Bubble Tea and Lip Gloss; `terma`, OpenTUI and the widgets on the awesome-textualize list serve as a
reference for what to bring in.

Rules when bringing something in from elsewhere: use the library's own vocabulary (do not copy names) and, when a
similar widget already exists, extend it with an option instead of creating another one.

## Done

- **Core:** `Model`, `Update` with decorators (`on`, `key`, `bind`, `mount`, `focus`), effects and dialogs
  (`toast`, `confirm`, `choose`, `prompt`, `palette`, `alert`, `menu`, `copy`, `pick_theme`, `pick_file`,
  `pick_date`, `pick_color`, `settings`, `find`), subscriptions (`every`), `Resource` for async data, workers
  (`work`, `cancel`) with progress and cancellation.
- **Ready-made state:** `Field` (undo, selection, word moves, search), `Selection`, `SelectState`, `Suggest`,
  `TagsState`, `DateState`, `Focus`, `Drag`, `MenuState`, `FormState`, `FinderState`, `ModalEditorState`,
  `NodeEditorState`.
- **Widgets:** all of them are classes; `Component` to build your own.
  - Layout: `Row`, `Col`, `Grid`, `Wrap`, `Padding`, `Align`, `Viewport` (windowed, scrolls both ways), `SplitPane`,
    `Overlay` (with a slide-in animation), `Modal`.
  - Forms: `Input`, `TextArea`, `Autocomplete`, `Select`, declarative `Form`, the modal (Vim-like) editor.
  - Navigation and data: `ListView`, `Table` (records, CSV, alignment, draggable rows), `Tree` (children on demand),
    `Tabs`, `Menu` (submenus, menu bar), `Finder` (fuzzy, with preview), `AstView`, `Markdown` (with tables).
  - Graphics: `Canvas`, `Image` (half blocks or the kitty protocol), `QRCode`, `Plot`, `Diagram` (flowchart and
    sequence, with `loop`/`alt`/`opt` blocks), `GraphView`, the node editor, frame effects (`Reveal`, `Rain`,
    `Snow`, `Fireworks`).
  - Frame: `Header` (with a clock), `Footer`/`Help` (every shortcut shown is clickable), `Tooltip`, toasts.
- **Look:** 13 themes with tested contrast, shadows, fallback to 256/16 colors and `NO_COLOR`, links (OSC 8),
  configurable default border, syntax highlighting (Python, JS/TS, Rust, Go, C, C++, Java, SQL, YAML, Bash, JSON,
  TOML).
- **Input:** mouse with release and drag, text selection inside a block copied on release (`App(select=True)`),
  bracketed paste, files dropped on the terminal, clipboard, the kitty keyboard protocol, window focus events.
- **Terminal:** full screen or inline (`App(inline=True)`, `run_inline`), suspend with `ctrl+z`, a hook for the
  real cursor (`Buffer.cursor`), kitty images.
- **Performance:** unchanged frames are skipped, text wrapping is cached, a `Viewport` draws only what is
  visible, `blit` and `put` copy whole rows.
- **Automation:** the pilot (`App.run(autopilot=..., headless=True)`) for automated flows and pytest, `Tester`,
  snapshots, asciicast recording (`record=`, `record_key=`), frame capture as SVG, ANSI or text.
- **Examples:** todo, counter, pomodoro, countdown, explorer (finder, search that opens folders), monitor, pipeline
  (node editor), editor (modal, several buffers), inline (prompts in a normal script), chat (agent with tools,
  permissions, sessions, compact).
- **Tooling:** clean lint and types (`ty`) in CI (Linux, macOS, Windows), package with the demo, hot reload,
  bench with four scenarios, a fuzz test and an interaction test for every gallery page.

## Next steps

### 1. Simpler API (decided: A + B, the core stays Elm)

- **A, automatic wiring:** every widget state in the model (Field, SelectState, FormState, FinderState, MenuState,
  TerminalState, ModalEditorState, NodeEditorState...) gets keys, clicks and paste when it has the focus, with no
  `update.bind`. Tab order comes from the order widgets appear in the view; a click focuses. No `Focus`, no manual
  ids, no `update.focus`. An open dropdown keeps the keys until it closes; a click outside closes it.
- **B, callbacks on the widget:** `Input(m.draft, on_submit=add)`, `Button("Save", on_click=save)`,
  `List(..., on_select=...)`, `Select(..., on_change=...)`, `Form(..., on_submit=...)`, `Finder(..., on_pick=...)`,
  `Menu(..., on_pick=...)`; a callback is `(model) -> model` or `(model, value) -> model`, and may return
  `(model, cmd)`. `picked(msg)`, `submitted(msg)` and `.change` go away.
- One name per widget where it makes sense; functional screens: `push(model, view, on_close=...)` / `pop(value)`;
  `Footer()` with no arguments; `tuitela/widgets` in subfolders, one widget per file; every example and demo
  page migrated, the old API removed; `examples/todo.py` in 60 to 80 lines.

### 2. After the new API

- Widgets: `Log`, `DirectoryTree`, masked input, cell editing in `Table`, a loading indicator over an area.
- The gallery covers everything the library offers, flags and options included.

### 3. Performance, after the new API (measure each item with bench.py and the import time; keep only what wins)

- `lazy(fn, *args)` in the view: rebuild and redraw a part only when its args change (identity), reusing its cells.
- Scroll with the terminal: when a `Viewport` scrolls N lines, use the scroll region (DECSTBM + CSI S/T) and write
  only the new lines; fall back to the normal repaint when it does not apply.
- Cap at about 30 frames per second while many messages arrive in a row (chat stream, embedded terminal output),
  without delaying the answer to keys.
- Styles as numbers: an index into a style table instead of a tuple per cell; byte-for-byte identical output.
- Optional mypyc build of the hot modules (buffer, diff, text), with the pure-Python fallback; still no required
  dependencies.
- Built-in meter: `TUITELA_PROFILE=1` shows the time of each frame (view, layout, drawing, diff) and the bytes
  written.

### 4. Loose ends

- Modal editor: macros, marks, named registers, block visual.

### 5. Final cleanup

- Review the whole codebase for repeated code, dead code, legacy from the old API and things in the wrong place
  (e.g. `BigText` still has its own copy of the small pixel font from `tuitela/render/font.py`).

### 6. Not verified on real hardware

- kitty keyboard, kitty images, focus events, suspend/resume and the OSC 52 clipboard were tested against the
  escape sequences, not on real terminals. Windows: later.

## Out of scope

PDF and video (they need large decoders), widgets that depend on external services, and Tailwind-style utility
classes (style strings already cover that).
