# Which piece to use

Names come from `tuitela`; effects and dialogs from `fx` (`from tuitela import fx`). Options are in
`help(tuitela.<Name>)`.

## Where the state lives

| The widget | In the model | How it changes |
|---|---|---|
| `Input`, `TextArea` | `Field` | by itself; read `m.draft.value`, clear with `Field()` |
| `List`, `Table`, `Tree` you only show | a plain tuple | the App keeps the marked row |
| `List`, `Table`, `Tree` whose marked row you read or move | `ListState`, `TableState`, `TreeState` | by itself |
| `Select`, `Tags`, `Calendar`, `Form`, `Finder`, `Log`, `Terminal`... | its own state (`SelectState`...) | by itself |
| `Checkbox`, `Switch`, `Slider`, `RadioGroup`, `Tabs`, `Paginator` | `bool`, `int`, `float` or `str` | you set it in `on_change` |
| `SequenceView` with `selected_step=` | `int`, nothing while no step is marked | you set it in `on_pick_step` |

A widget over a plain value with no `on_change` never changes: that is the usual cause of "the checkbox does
nothing".

## Asking for a value

| You need | Use | Not |
|---|---|---|
| one line of text | `Input` (`password=`, `mask=`, `prefix=`) | |
| several lines | `TextArea` | `ModalEditor`, unless the user wants Vim keys |
| yes or no, applied at once | `Switch` | |
| yes or no, part of a form | `Checkbox` | |
| one of a few options, all visible | `RadioGroup` | |
| one of many options | `Select`; `Autocomplete` when typing finds it faster | a `RadioGroup` of ten rows |
| several of a list | `List(multi=True)` | a column of `Checkbox` |
| free labels | `Tags` | |
| a number in a range | `Slider` | |
| a date | `Calendar`, or `fx.pick_date` for a dialog | |
| key and value pairs | `KeyValueEditor` | |
| several fields with validation | `Form` with `FormState` and `FormItem` | validating by hand |
| a field with a hint and an error, in a layout of your own | `FormField` around the widget | |

## Showing data

| You have | Use |
|---|---|
| rows of one thing | `List(render=)`, with `ListGroup` for headers |
| rows with columns | `Table`: it sorts, edits and keeps columns fixed |
| something nested | `Tree`; `file_roots`, `json_tree` and `ast_tree` build the nodes |
| search with a preview | `Finder` |
| lines that keep arriving | `Log` with `LogState`; `LogHandler` for the `logging` module |
| formatted text | `Markdown`; `Code` for source; `Diff` for changes |
| a Python value or an exception | `Pretty`, `Traceback` |
| calls or messages between parties, in order | `SequenceView` with `aside=` for times and `detail=` for a line under the arrow; `compact=True` when there are many; when it grows, `sticky=True` and a `Viewport(anchor="bottom")` around it |
| long content of any kind | `Viewport` around it |
| a part to hide | `Collapsible` |
| a trend in one line | `Sparkline` |
| series over time, amounts to compare | `LineChart`, `BarChart` |
| a share of a whole, now | `Gauge` |
| a short status | `Text("up", badge="success")` |

`List`, `Table`, `Tree` and `Log` scroll by themselves: do not put them in a `Viewport`.

## Telling what is going on

| It is | Use |
|---|---|
| done, nothing to decide | `fx.toast("saved", "success")` |
| wrong in one field | the field's error (`Form`, `FormField`), beside it |
| wrong and stays so | `Panel(..., kind="warning")` in the page |
| something the user must read | `fx.alert` |
| work with a known length | `Progress` |
| work of unknown length | `Spinner` |

## Laying it out

| You want | Use |
|---|---|
| a header, a footer or a sidebar around a body | `Dock(body, top=, bottom=, left=, right=)` |
| things side by side or stacked | `Row`, `Col` with `gap=` and `grow=` |
| cards in columns | `Grid(columns="1fr 1fr")`, or `Grid(min_cell=24)` to fit as many as it can |
| another layout on a narrow screen | `Fit({0: narrow, 80: wide})` |
| two panes the user resizes | `SplitPane` |
| chips that go to the next line | `Wrap` |
| a border that lights up with the focus | `Panel`; `Box` when it should not |
| something in the middle | `Center` |
| pages of equal weight | `Tabs(body=)` |
| steps in order | `Stepper`, or a `Form` with `page=` |

## Dialogs, screens and jobs

| You want | Use |
|---|---|
| yes or no | `fx.confirm` (`danger=True` when it destroys something) |
| one line of text | `fx.prompt` |
| one of a few answers | `fx.choose` |
| one of many, with search; a command palette | `fx.find`, with `ListGroup` for headers |
| a menu at a point | `fx.menu(items, at=(x, y))` |
| a file, a color, a theme | `fx.pick_file`, `fx.pick_color`, `fx.pick_theme` |
| preferences | `fx.settings` with `Setting` |
| a dialog of your own | `fx.push(model, view, on_close=fn, modal=True)` with a `Modal` |
| a full screen to come back from | `fx.push` without `modal=` |
| something slow, once | `fx.work(fn, name=, on_done=, on_error=)` |
| something slow, with progress | the same, with a generator and `on_progress=` |
| a job that never ends | `fx.work(..., own_thread=True, stop=True)` |
| something every few seconds | `@update.every(seconds, when=)` |
| an editor or a pager in the whole terminal | `fx.run(argv)` |
| a shell inside a panel | `Terminal` |
| a question inside a plain script | `run_inline` |

Two jobs with the same `name=` do not run together: the new one replaces the old, and jobs with no name share one.
That is right for a search as you type, and wrong for two downloads: give each its own name.
