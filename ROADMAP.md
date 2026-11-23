# tela roadmap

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

### 1. Loose ends

- Text fields still draw their own cursor; make `Input` and `TextArea` use the real one (`Buffer.cursor`) after
  checking it on real terminals.
- Selection: word on double click, line on triple click.
- `pick_file(save=True)`: ←/→ open folders, so the name cursor only moves with home/end; revisit.
- `Autocomplete`: a click on a row assumes the default number of visible rows.
- Node editor: wires on the same line merge visually; the canvas does not follow the selected box.
- Modal editor: macros, marks, named registers, block visual, regex search.
- Diagrams: more than two levels of nested sequence blocks can touch neighbouring notes.
- Keep the node tree between frames and measure only what changed (tried once: no gain after the text cache).

### 2. Not verified on real hardware

- The Windows driver has never run on a real Windows machine.
- kitty keyboard, kitty images, focus events and suspend/resume were tested against the sequences, not against
  real terminals.
- OSC 52 clipboard depends on the terminal allowing it.

### 3. Decided against, for now

- A Rust core (buffer, diff, layout): it would end "pure Python, no dependencies", which is the point of the
  library. Revisit only if a real app is too slow after the work above.

## Out of scope

PDF and video (they need large decoders), widgets that depend on external services, and Tailwind-style utility
classes (style strings already cover that).
