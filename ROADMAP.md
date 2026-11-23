# tela roadmap

The library's goal: good-looking, simple to use and fast. The API draws on Textual, the performance on Ratatui, the
look on Bubble Tea and Lip Gloss; `terma`, OpenTUI and the widgets on the awesome-textualize list serve as a
reference for what to bring in.

Rules when bringing something in from elsewhere: use the library's own vocabulary (do not copy names) and, when a
similar widget already exists, extend it with an option instead of creating another one.

## Done

- **Core:** `Model`, `Update` with decorators (`on`, `key`, `bind`, `mount`, `focus`), effects and dialogs
  (`toast`, `confirm`, `choose`, `prompt`, `palette`, `alert`, `menu`, `copy`, `pick_theme`, `pick_file`,
  `pick_date`, `pick_color`), subscriptions (`every`), `Resource` for async data.
- **Ready-made state:** `Field` (undo, selection, word moves, search), `Selection`, `Suggest`, `TagsState`,
  `DateState`, `Focus`, `Drag`.
- **Widgets:** all of them are classes; `Component` to build your own. Layout, form, navigation,
  indicators, panes (`SplitPane`, `Tooltip`, `Menu` with submenus and a menu bar), choices, time, graphics (`Canvas`, `Image`,
  `QRCode`, `Plot`), text diagrams (`Diagram`: flowchart and sequence) and graphs (`Graph`, `GraphView`).
- **Look:** 13 themes with tested contrast, shadows, fallback to 256/16 colors and `NO_COLOR`, links (OSC 8),
  configurable default border.
- **Input:** mouse with release and drag, bracketed paste, file dropped on the terminal, clipboard.
- **Layout of the code:** `tela/core` (app, update, effects, state, terminal), `tela/render` (buffer, nodes, style, theme),
  `tela/layout` (`box`, `stack`, `overlay`, `viewport`, `panes`), `tela/widgets`, `tela/graphics`, `tela/demo` (one
  page per file). Everything public is imported from `tela`. Tests grouped by the same folders.
- **Automation and background:** workers (`work`, `cancel`) with progress and cancellation; pilot (`App.run(autopilot=...,
  headless=True)`) for automated flows and pytest; asciicast recording (`record=`, `record_key=`); frame
  capture as SVG, ANSI or text (`save_frame`).
- **Tooling:** clean lint and types (`ty`), CI (Linux, macOS, Windows), 86% coverage, package with the demo,
  `Tester` and snapshots, SVG export, hot reload, bench with two scenarios.

## Next steps, from the simplest and most useful to the most complex

### 1. Small loose ends

- `Diagram`: `loop`/`alt` blocks in sequences, horizontal scrolling for wide graphs.

### 2. Options on widgets that already exist

- `Table`: drag to reorder rows.
- `Menu`: open the submenu to the left when it does not fit on the right.
- `pick_file(save=True)`: ←/→ open folders, so the name cursor only moves with home/end; revisit.
- `Tree`: pluggable children provider (remote folders, data on demand).
- `Overlay`: animated entry (a sidebar that slides in).
- `Wrap`: children that wrap into lines; `Padding` and `Align` as `Box` shortcuts.
- Declarative `Form`: fields, validation and submit on top of `Focus` and `Field`.
- `pick_color`: edit and generate a palette.
- `AstView`: syntax tree of Python code, on top of `Tree`.

### 3. Performance

- Do not redraw when the model did not change.
- Cache `Text` line wrapping by (text, width).
- `Viewport` draws only the visible window.
- Keep the tree between frames and measure only what changed.

### 4. Terminal

- Real terminal cursor in text fields.
- Images through the kitty protocol (the sequence is already generated; the hook in the core is missing).
- Inline mode: `App(inline=True)` draws right below the prompt, in the normal terminal, without the alternate
  screen and outside the full-screen loop (a form, a progress bar or a picker in the middle of a script); when it
  ends, what was drawn stays in the terminal history.
- Suspend with `ctrl+z`, window focus events.
- kitty keyboard protocol, for real `ctrl+shift+letter`, `ctrl+enter` and `ctrl+backspace`.
- Run the Windows driver on a real Windows machine.

### 5. Complex items (last)

- fzf-style finder, with preview, built into the explorer example.
- Visual effects: snow, character rain, fireworks, text that reveals itself.
- Node editor: draggable boxes and links created by dragging from one port to another.
- Sample modal editor (normal, insert and visual modes, motions and operators) with a support module.
- Basic embedded terminal (Linux and macOS only) as an example, with an integration module.
- Sample multiplexer, on top of the embedded terminal and `SplitPane`.
- Rust core (buffer, diff, layout) without changing the API.

## Out of scope

PDF and video (they need large decoders), widgets that depend on external services, and Tailwind-style utility
classes (style strings already cover that).
