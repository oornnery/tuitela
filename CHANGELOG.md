# Changelog

All notable changes to tuitela. Versions follow [Semantic Versioning](https://semver.org/); before 1.0 the API can
change in any minor version.

## [0.0.7] - 2026-11-24

### Changed
- The library is named `tuitela`; imports load each name on first use (`import tuitela` takes ~18 ms).

### Added
- `Logo` with pixel fonts, word and line selection by double and triple click, modal editor registers, marks,
  macros and block visual.

## [0.0.6] - 2026-11-23

### Added
- Node editor and the pipeline example; inline mode, suspend, focus events, kitty keyboard and images; the modal
  (Vim-like) editor and the editor example; an embedded terminal with the terminal and mux examples; copy buttons on
  code blocks.

## [0.0.5] - 2026-11-23

### Added
- Wrap, Align, sliding overlays, Tree loading on demand, draggable table rows, the declarative Form, AstView,
  clickable shortcuts, the Clock, mouse text selection, the fuzzy Finder, frame effects and the countdown example.

### Performance
- Unchanged frames are skipped, text wrapping is cached, the Viewport draws only what is visible.

## [0.0.4] - 2026-11-23

### Added
- Background workers, the autopilot, session recording and frame capture.
- English everywhere: code, docs, interface and tests; random input tests for every demo page.

## [0.0.3] - 2026-11-23

### Added
- Menu bar with submenus, save dialog, Table from records and CSV, Markdown tables, the settings dialog, a chat
  example with a side panel, preferences and session titles.

## [0.0.2] - 2026-11-23

### Added
- Field editing with undo, selection and search; dates; Canvas, Image (pure-Python PNG), QR codes and plots; drag
  and drop; text diagrams; shadows, more themes and links.
- The package split into core, render, layout, widgets and graphics; lint, types and CI.

## [0.0.1] - 2026-11-23

### Added
- First version: Elm-style App, diff rendering, widgets as classes, the demo gallery, the chat example, and the
  pomodoro, explorer and monitor examples.

[0.0.7]: https://github.com/oornnery/tuitela/compare/v0.0.6...v0.0.7
[0.0.6]: https://github.com/oornnery/tuitela/compare/v0.0.5...v0.0.6
[0.0.5]: https://github.com/oornnery/tuitela/compare/v0.0.4...v0.0.5
[0.0.4]: https://github.com/oornnery/tuitela/compare/v0.0.3...v0.0.4
[0.0.3]: https://github.com/oornnery/tuitela/compare/v0.0.2...v0.0.3
[0.0.2]: https://github.com/oornnery/tuitela/compare/v0.0.1...v0.0.2
[0.0.1]: https://github.com/oornnery/tuitela/releases/tag/v0.0.1
