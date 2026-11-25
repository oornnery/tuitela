# Gallery

Every image here is drawn by tuitela itself: the examples and the demo run headless, driven
with keys, typing and clicks. Still shots are SVG; animations are GIF.

[Back to the README](../README.md) · [Português (Brasil)](../README.pt-BR.md) · [Reference](#reference): every
demo page with its image and its code

## Animations

**The banner**: the `Logo` widget drawing the name over rain, as the chat example opens.

![Banner](images/banner.gif)

**The demo**: moving through the pages, typing in a form, opening the command finder and a confirm dialog.

![The demo](images/demo.gif)

**Counter**: `+` and `-`, then the buttons; below zero the value turns red.

![Counter](images/counter-demo.gif)

**Todo**: adding a task, checking it, and clearing the done ones through the confirm dialog.

![Todo](images/todo-demo.gif)

**Pomodoro**: a one-minute focus cycle, from the start to the break.

![Pomodoro](images/pomodoro-demo.gif)

**Countdown**: a preset and a custom timer, big digits then the arc, fireworks when it ends.

![Countdown](images/countdown-demo.gif)

**Explorer**: a text file, Markdown, an image and code in the preview.

![Explorer](images/explorer-demo.gif)

**Monitor**: live (simulated) readings, the process tree and a filter.

![Monitor](images/monitor-demo.gif)

**Editor**: a change, the file tree, and a substitution.

![Editor](images/editor-demo.gif)

**Pipeline**: a number changes and the values flow; a box is added, moved and wired with the mouse.

![Pipeline](images/pipeline-demo.gif)

**Terminal**: a few commands in a shell inside a panel.

![Terminal](images/terminal-demo.gif)

**Mux**: a split to the right, one below, a command in each pane and a zoom.

![Mux](images/mux-demo.gif)

**Inline**: a question, a choice and a progress bar inside a plain script.

![Inline](images/inline-demo.gif)

**Stress**: every load at once, with the frame meter.

![Stress](images/stress-demo.gif)

**Chat**: the opening logo, the `/` menu and the `/model` picker.

![Chat](images/chat-demo.gif)

## Still images of the examples

| | |
|---|---|
| **Counter** ![Counter](images/counter.svg) | **Todo** ![Todo](images/todo.svg) |
| **Monitor** ![Monitor](images/monitor.svg) | **Explorer** ![Explorer](images/explorer.svg) |
| **Editor** ![Editor](images/editor.svg) | **Chat** ![Chat](images/chat.svg) |
| **Stress** ![Stress](images/stress.svg) | |

## Demo pages

| | |
|---|---|
| **Text and styles** ![Text and styles](images/demo-text.svg) | **Layout** ![Layout](images/demo-layout.svg) |
| **Form** ![Form](images/demo-form.svg) | **Table** ![Table](images/demo-table.svg) |
| **Charts** ![Charts](images/demo-charts.svg) | **Graphics** ![Graphics](images/demo-graphics.svg) |
| **Dashboard** ![Dashboard](images/demo-dashboard.svg) | **A dialog over a page** ![Dialog](images/demo-dialog.svg) |

<!-- reference: written by tests/docs/test_reference.py -->

## Reference

Every page of the demo, with what it shows, an animation of it in use (a still when nothing on it moves) and its sample code, one file per group:

[Basics](basics.md) · [Input](input.md) · [Data](data.md) · [Visual](visual.md) · [App](app.md)

Where each name of the public API is shown:

| Name | Pages |
|---|---|
| `Align` | [Layout extras](basics.md#layout-extras) · [Layers](app.md#layers) |
| `App` | [Selection](app.md#selection) · [Tools](app.md#tools) · [Themes](app.md#themes) |
| `area_text` | [Selection](app.md#selection) |
| `ast_tree` | [Forms extra](input.md#forms-extra) |
| `Autocomplete` | [Autocomplete](input.md#autocomplete) |
| `BarChart` | [Charts](visual.md#charts) |
| `BigText` | [BigText](visual.md#bigtext) |
| `blend` | [Animations](visual.md#animations) |
| `Box` | [Layout](basics.md#layout) · [Layout extras](basics.md#layout-extras) · [Boxes](basics.md#boxes) · [Loading](app.md#loading) |
| `Breadcrumbs` | [Controls](input.md#controls) |
| `Button` | [Looks](basics.md#looks) · [Panes](basics.md#panes) · [Form](input.md#form) · [Buttons](input.md#buttons) · [Choices](input.md#choices) |
| `Calendar` | [Input extras](input.md#input-extras) · [Widgets+](visual.md#widgets) |
| `cancel` | [Workers](app.md#workers) |
| `Canvas` | [Chart options](visual.md#chart-options) · [Graphics](visual.md#graphics) |
| `Center` | [Layout extras](basics.md#layout-extras) |
| `Checkbox` | [Looks](basics.md#looks) · [Form](input.md#form) · [Buttons](input.md#buttons) |
| `choose` | [Dialogs](app.md#dialogs) |
| `Click` | [Events](app.md#events) |
| `Clickable` | [Panes](basics.md#panes) · [Buttons](input.md#buttons) |
| `Clock` | [Frame](basics.md#frame) |
| `Code` | [Files](data.md#files) · [Code](data.md#code) |
| `Col` | [Layout](basics.md#layout) · [Alignment](basics.md#alignment) |
| `Collapsible` | [Collapsible](data.md#collapsible) · [Dashboard](visual.md#dashboard) |
| `color_mode` | [Themes](app.md#themes) |
| `Component` | [Components](basics.md#components) |
| `confirm` | [Dialogs](app.md#dialogs) |
| `copy` | [Editing](input.md#editing) · [JSON](data.md#json) |
| `current_theme` | [Layers](app.md#layers) |
| `Diagram` | [Diagrams](visual.md#diagrams) |
| `Diff` | [Code](data.md#code) · [Widgets+](visual.md#widgets) |
| `Dock` | [Frame](basics.md#frame) |
| `Drag` | [Drag and drop](app.md#drag-and-drop) |
| `drag_ghost` | [Drag and drop](app.md#drag-and-drop) |
| `dropped_paths` | [Drag and drop](app.md#drag-and-drop) |
| `Field` | [Validation](input.md#validation) · [Key-value](input.md#key-value) · [Screens](app.md#screens) |
| `file_roots` | [Files](data.md#files) |
| `find` | [Dialogs](app.md#dialogs) |
| `Finder` | [Finder](data.md#finder) · [Data extras](data.md#data-extras) |
| `FinderState` | [Finder](data.md#finder) |
| `Fireworks` | [Effects](visual.md#effects) · [Effect variants](visual.md#effect-variants) |
| `Fit` | [Layout](basics.md#layout) |
| `Footer` | [Looks](basics.md#looks) · [Frame](basics.md#frame) |
| `Form` | [Forms extra](input.md#forms-extra) |
| `FormField` | [Validation](input.md#validation) |
| `FormItem` | [Forms extra](input.md#forms-extra) |
| `FormState` | [Forms extra](input.md#forms-extra) |
| `frame_now` | [Animations](visual.md#animations) |
| `FrameMeter` | [Tools](app.md#tools) |
| `fuzzy_filter` | [Autocomplete](input.md#autocomplete) |
| `Gauge` | [Timers](visual.md#timers) |
| `Graph` | [Diagrams](visual.md#diagrams) |
| `GraphEdge` | [Diagrams](visual.md#diagrams) |
| `GraphNode` | [Diagrams](visual.md#diagrams) |
| `GraphView` | [Diagrams](visual.md#diagrams) |
| `Grid` | [Layout](basics.md#layout) · [Dashboard](visual.md#dashboard) |
| `Header` | [Looks](basics.md#looks) · [Frame](basics.md#frame) · [Tools](app.md#tools) |
| `Heatmap` | [Chart options](visual.md#chart-options) · [Timers](visual.md#timers) |
| `Help` | [Frame](basics.md#frame) · [Layers](app.md#layers) |
| `Image` | [Chart options](visual.md#chart-options) · [Graphics](visual.md#graphics) |
| `Input` | [Form](input.md#form) · [Fields](input.md#fields) · [Editing](input.md#editing) · [Validation](input.md#validation) · [Screens](app.md#screens) |
| `json_tree` | [JSON](data.md#json) |
| `Key` | [Events](app.md#events) |
| `KeyValueEditor` | [Key-value](input.md#key-value) |
| `KeyValueRow` | [Key-value](input.md#key-value) |
| `KeyValueState` | [Key-value](input.md#key-value) |
| `Layers` | [Layout extras](basics.md#layout-extras) · [Layers](app.md#layers) · [Drag and drop](app.md#drag-and-drop) |
| `LineChart` | [Chart options](visual.md#chart-options) · [Widgets+](visual.md#widgets) |
| `List` | [Choices](input.md#choices) · [Lists](data.md#lists) · [Data extras](data.md#data-extras) · [Drag and drop](app.md#drag-and-drop) · [Async data](app.md#async-data) |
| `Log` | [Log view](data.md#log-view) · [Live log](app.md#live-log) |
| `Logo` | [Effect variants](visual.md#effect-variants) · [Logo](visual.md#logo) |
| `LogState` | [Log view](data.md#log-view) |
| `Markdown` | [Markdown](data.md#markdown) |
| `markup` | [Text](basics.md#text) |
| `Menu` | [Panes](basics.md#panes) · [Data extras](data.md#data-extras) |
| `menu` | [Panes](basics.md#panes) |
| `MenuState` | [Panes](basics.md#panes) |
| `Modal` | [Screens](app.md#screens) · [Layers](app.md#layers) |
| `ModalEditor` | [Modal editor](input.md#modal-editor) · [Input extras](input.md#input-extras) |
| `ModalEditorState` | [Modal editor](input.md#modal-editor) |
| `Model` | [Terminal](app.md#terminal) |
| `move_between` | [Drag and drop](app.md#drag-and-drop) |
| `Node` | [Custom widgets](basics.md#custom-widgets) |
| `NodeBox` | [Node editor](visual.md#node-editor) |
| `NodeEditor` | [Node editor](visual.md#node-editor) |
| `NodeEditorState` | [Node editor](visual.md#node-editor) |
| `Paginator` | [Tabs](data.md#tabs) |
| `Panel` | [Layout extras](basics.md#layout-extras) · [Alignment](basics.md#alignment) · [Boxes](basics.md#boxes) · [Components](basics.md#components) · [Effects](visual.md#effects) · [Layers](app.md#layers) · [Selection](app.md#selection) · [Async data](app.md#async-data) · [Loading](app.md#loading) · [Terminal](app.md#terminal) |
| `pick_color` | [Pickers](input.md#pickers) |
| `pick_date` | [Pickers](input.md#pickers) |
| `pick_file` | [Pickers](input.md#pickers) |
| `pick_theme` | [Themes](app.md#themes) |
| `Pixels` | [Graphics](visual.md#graphics) |
| `Plot` | [Chart options](visual.md#chart-options) · [Graphics](visual.md#graphics) |
| `pop` | [Screens](app.md#screens) |
| `Progress` | [Charts](visual.md#charts) |
| `prompt` | [Dialogs](app.md#dialogs) |
| `pulse` | [Animations](visual.md#animations) |
| `push` | [Screens](app.md#screens) |
| `QRCode` | [Graphics](visual.md#graphics) |
| `RadioGroup` | [Looks](basics.md#looks) · [Choices](input.md#choices) |
| `Rain` | [Effects](visual.md#effects) · [Effect variants](visual.md#effect-variants) |
| `Reveal` | [Animations](visual.md#animations) · [Effects](visual.md#effects) · [Effect variants](visual.md#effect-variants) |
| `Row` | [Layout](basics.md#layout) · [Alignment](basics.md#alignment) · [Boxes](basics.md#boxes) · [Frame](basics.md#frame) |
| `Rule` | [Frame](basics.md#frame) |
| `run_inline` | [Tools](app.md#tools) |
| `save_frame` | [Tools](app.md#tools) |
| `Scope` | [Sub-models](app.md#sub-models) |
| `Scroll` | [Events](app.md#events) |
| `Select` | [Form](input.md#form) · [Input extras](input.md#input-extras) |
| `Sequence` | [Diagrams](visual.md#diagrams) |
| `SequenceView` | [Diagrams](visual.md#diagrams) |
| `set_border` | [Tools](app.md#tools) |
| `set_solid` | [Looks](basics.md#looks) |
| `Setting` | [Settings](app.md#settings) |
| `settings` | [Settings](app.md#settings) |
| `Shimmer` | [JSON](data.md#json) · [Effect variants](visual.md#effect-variants) |
| `Slider` | [Looks](basics.md#looks) · [Controls](input.md#controls) |
| `Snow` | [Effects](visual.md#effects) · [Effect variants](visual.md#effect-variants) |
| `Spacer` | [Frame](basics.md#frame) |
| `Span` | [Layout](basics.md#layout) |
| `Sparkline` | [Components](basics.md#components) · [Charts](visual.md#charts) |
| `Spinner` | [Charts](visual.md#charts) |
| `SplitPane` | [Scrolling](basics.md#scrolling) · [Panes](basics.md#panes) |
| `Stack` | [Alignment](basics.md#alignment) |
| `Stepper` | [Looks](basics.md#looks) · [Choices](input.md#choices) |
| `Style` | [Text](basics.md#text) |
| `Suggest` | [Autocomplete](input.md#autocomplete) |
| `Switch` | [Looks](basics.md#looks) · [Form](input.md#form) · [Buttons](input.md#buttons) |
| `Table` | [Layout extras](basics.md#layout-extras) · [Table](data.md#table) · [Data extras](data.md#data-extras) |
| `TableState` | [Table](data.md#table) |
| `Tabs` | [Looks](basics.md#looks) · [Choices](input.md#choices) · [Tabs](data.md#tabs) · [Data extras](data.md#data-extras) |
| `Tags` | [Controls](input.md#controls) · [Input extras](input.md#input-extras) |
| `Terminal` | [Terminal](app.md#terminal) |
| `TerminalState` | [Terminal](app.md#terminal) |
| `Text` | [Text](basics.md#text) · [Frame](basics.md#frame) · [Components](basics.md#components) · [Panes](basics.md#panes) · [Buttons](input.md#buttons) · [Layers](app.md#layers) |
| `TextArea` | [Fields](input.md#fields) · [Editing](input.md#editing) · [Input extras](input.md#input-extras) |
| `Theme` | [Themes](app.md#themes) |
| `ThemePicker` | [Layers](app.md#layers) |
| `Timer` | [Timers](visual.md#timers) · [Animations](visual.md#animations) |
| `TimerState` | [Timers](visual.md#timers) |
| `Toast` | [Layers](app.md#layers) |
| `toast` | [Editing](input.md#editing) · [Dialogs](app.md#dialogs) |
| `Toasts` | [Layers](app.md#layers) |
| `Tooltip` | [Scrolling](basics.md#scrolling) · [Panes](basics.md#panes) |
| `Tree` | [Forms extra](input.md#forms-extra) · [Lists](data.md#lists) · [Files](data.md#files) · [JSON](data.md#json) · [Data extras](data.md#data-extras) |
| `TreeState` | [Files](data.md#files) · [JSON](data.md#json) |
| `Tween` | [Animations](visual.md#animations) |
| `unmask` | [Fields](input.md#fields) |
| `Update` | [Sub-models](app.md#sub-models) |
| `Viewport` | [Scrolling](basics.md#scrolling) · [Files](data.md#files) · [Markdown](data.md#markdown) · [Selection](app.md#selection) |
| `Widget` | [Custom widgets](basics.md#custom-widgets) |
| `Wire` | [Node editor](visual.md#node-editor) |
| `work` | [Async data](app.md#async-data) · [Workers](app.md#workers) |
| `Wrap` | [Layout extras](basics.md#layout-extras) · [Settings](app.md#settings) |

<!-- reference: end -->
