# Input

The Input pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code behind it.

[Back to the gallery](README.md) · [Basics](basics.md) · **Input** · [Data](data.md) · [Visual](visual.md) · [App](app.md)

## Form

Form: Input, TextArea, Switch, Select, Checkbox and Button; tab walks them in the order they are drawn.

![Form](images/pages/input-form.gif)

```python
Input(m.name, placeholder="your name", on_submit=save)    # save(m, text)
Switch(m.active, "notifications", on_change=set_active)   # plain values: a callback
Select(m.mode)        Checkbox(m.agree, "I accept", on_change=set_agree)
Button("Save", variant="primary", on_click=save)  # return m, fx.toast("saved")
```

Names in the sample: `Button`, `Checkbox`, `Input`, `Select`, `Switch`.

The whole page: [tuitela/demo/pages/input/form.py](../tuitela/demo/pages/input/form.py).

## Buttons

Buttons: one button in each of the five variants (v) and both looks (s): plain (brackets; filled only while
focused) and solid (always a block of color); sizes and styles, one handler for many buttons with `value=`,
Checkbox (s too) and Switch, a Clickable (any node as a click target) and a link (a Button with `link=`: focusable,
opened by the terminal).

![Buttons](images/pages/input-buttons.gif)

```python
Button("Save", variant="primary", on_click=save)    # save(m): click, enter or space
Button("Save", variant="primary", solid=True)       # a block of color, no brackets
Button("Delete", variant="error", on_click=remove, value=i)     # remove(m, i)
Button("Wide", width=16)   Button("Fills", grow=1)   Button("Quiet", style="italic")
Checkbox(m.agree, "I accept", on_change=set_agree)     # solid=True: a filled box
Switch(m.sound, "sound", on_change=set_sound)        # plain values: a callback each
Clickable(Text("✕"), on_click=clear, tip="clear")     # any node as a click target
Button("docs", link="https://tuitela.dev", on_click=opened)  # a link, focusable
```

Names in the sample: `Button`, `Checkbox`, `Clickable`, `Switch`, `Text`.

The whole page: [tuitela/demo/pages/input/buttons.py](../tuitela/demo/pages/input/buttons.py).

## Forms extra

Forms extra: a declarative Form in two steps (Next checks each one) with validation, a multi-select field
and submit; the syntax tree next to the code it reads.

![Forms extra](images/pages/input-forms-extra.gif)

```python
form = FormState((
    FormItem("email", "E-mail", required=True, validate=check, page="Account"),
    FormItem("extras", "Extras", "multi", options=EXTRAS, maximum=2, page="Plan"),
    FormItem("terms", "I accept", "check", required=True, page="Plan")))
Form(m.form, on_submit=send)    # Back and Next per page; send(m, values) at the end
Tree(ast_tree(source), on_pick=show_lines)     # node.data: (first, last) line
```

Names in the sample: `ast_tree`, `Form`, `FormItem`, `FormState`, `Tree`.

The whole page: [tuitela/demo/pages/input/declarative.py](../tuitela/demo/pages/input/declarative.py).

## Fields

Fields: variations of Input and TextArea, a masked Input, a code editor with highlighting, a TextArea whose line
numbers f3 switches and one Input whose look f2 switches (plain, its own box with a label, a line under it, a
filled block). In a TextArea tab indents and shift+tab leaves it. The page keys are function keys: letters go
into the focused field.

![Fields](images/pages/input-fields.gif)

```python
Input(m.text, placeholder="type something…")    Input(m.password, password=True)
Input(m.phone, mask="(00) 00000-0000")    unmask(m.phone.value, MASK)  # "11987654321"
TextArea(m.notes, line_numbers=True, on_cancel=leave)  # tab indents, ⇧tab/esc: leave
TextArea(m.code, language="python", line_numbers=True)   # editor with highlighting
Input(m.cmd, look="box", label="Shell")    # "plain" (default), "underline", "filled"
```

Names in the sample: `Input`, `TextArea`, `unmask`.

The whole page: [tuitela/demo/pages/input/fields.py](../tuitela/demo/pages/input/fields.py).

## Editing

Editing: TextArea with undo/redo, selection, search with `Field.find` and copy to the clipboard.

![Editing](images/pages/input-editing.gif)

```python
TextArea(m.text, line_numbers=True)    # undo, selection, words: all in the Field
Input(m.query, on_submit=find_next)
m.set(text=m.text.find(m.query.value))       # selects the next match
return m, [fx.copy(m.text.copy()), fx.toast("copied")]
```

Names in the sample: `Input`, `TextArea`.

The whole page: [tuitela/demo/pages/input/editing.py](../tuitela/demo/pages/input/editing.py).

## Modal editor

Modal editor: a Vim-like buffer with sample code; `:w` and `:q` only say what an app would do.

![Modal editor](images/pages/input-modal-editor.gif)

```python
editor: ModalEditorState = ModalEditorState().load(source)       # in the model
ModalEditor(m.editor, on_command=run, language="python", relative=True)
ModalEditor(m.editor, commands=[("w", "Write the buffer")])   # listed while typing :
def run(m, cmd): ...          # EditorCommand("w", "notes.txt") for ":w notes.txt"
m.editor.registers    m.editor.marks    m.editor.macro_into    # all in the state
```

Names in the sample: `ModalEditor`, `ModalEditorState`.

The whole page: [tuitela/demo/pages/input/modal.py](../tuitela/demo/pages/input/modal.py).

## Validation

Validation: FormField with error, hint and counter; Input with prefix; Field with filters.

![Validation](images/pages/input-validation.gif)

```python
postal = Field(allowed=r"[0-9]", max_length=8)       # digits only, up to 8
FormField("Postal code", Input(m.postal), error=err, counter=(len(m.postal.value), 8))
Input(m.amount, prefix="$ ", suffix=" USD")       Input(m.password, password=True)
```

Names in the sample: `Field`, `FormField`, `Input`.

The whole page: [tuitela/demo/pages/input/validation.py](../tuitela/demo/pages/input/validation.py).

## Autocomplete

Autocomplete: a field with suggestions in a floating dropdown, by prefix or fuzzy search, or with rows the page
works out itself (commands that start with `/`), shown as a command line does: the names in columns and the
description of the marked one in a box.

![Autocomplete](images/pages/input-autocomplete.gif)

```python
field: AutocompleteState = AutocompleteState()  # fuzzy=True: fuzzy search
Autocomplete(m.field, ITEMS, placeholder="…", on_pick=picked)   # picked(m, text)
# ITEMS: str or (text, description); a click outside closes the dropdown
rows = fuzzy_filter(m.draft.value, COMMANDS)        # letters in order, best first
Autocomplete(m.draft, suggestions=rows, index=m.menu, query=m.draft.value,
             keeps=("tab",), max_rows=3, columns=True,    # a plain Field: your rows,
             on_change=edited, on_submit=run)             # shown as a command line
```

Names in the sample: `Autocomplete`, `AutocompleteState`, `fuzzy_filter`.

The whole page: [tuitela/demo/pages/input/autocomplete.py](../tuitela/demo/pages/input/autocomplete.py).

## Controls

Controls: Slider (f2 shows or hides its label), Tags and Breadcrumbs (f3 changes the separator). The page keys
are function keys: letters go into Tags while it has the focus.

![Controls](images/pages/input-controls.gif)

```python
Slider(m.volume, step=5, on_change=set_volume)   # set_volume(m, value); label=False
Tags(m.tags)                                  # TagsState: typing, enter, ⌫, clicks
Breadcrumbs(("home", "docs"), on_pick=go_to, separator=" / ")   # go_to(m, index)
```

Names in the sample: `Breadcrumbs`, `Slider`, `Tags`.

The whole page: [tuitela/demo/pages/input/controls.py](../tuitela/demo/pages/input/controls.py).

## Choices

Choices: RadioGroup, a List with checkboxes, Stepper and closable Tabs; s switches the RadioGroup, the Stepper
and the Tabs between the plain look and solid=True.

![Choices](images/pages/input-choices.gif)

```python
RadioGroup(["small", "medium"], m.size, on_change=set_size)    # set_size(m, option)
RadioGroup(SIZES, m.size, on_change=set_size, solid=True)      # marks as blocks
List(m.langs, multi=True)            # ListState(LANGS).chosen: space, a, n, clicks
Stepper(STEPS, m.step, on_change=go_step)       Button("Next", on_click=advance)
Tabs(m.tabs, m.tab, on_change=set_tab, on_close=close, solid=True)   # × closes
```

Names in the sample: `Button`, `List`, `RadioGroup`, `Stepper`, `Tabs`.

The whole page: [tuitela/demo/pages/input/choices.py](../tuitela/demo/pages/input/choices.py).

## Key-value

Key-value: KeyValueEditor for headers, with rows switched on and off and the pairs it gives.

![Key-value](images/pages/input-key-value.gif)

```python
headers = KeyValueState((KeyValueRow(True, Field("Accept"), Field("*/*")),))
KeyValueEditor(m.headers, on_change=changed)   # changed(m, pairs) on each change
m.headers.pairs()     # (("Accept", "*/*"),): the enabled rows with a key
```

Names in the sample: `Field`, `KeyValueEditor`, `KeyValueRow`, `KeyValueState`.

The whole page: [tuitela/demo/pages/input/pairs.py](../tuitela/demo/pages/input/pairs.py).

## Pickers

Pickers: ready-made dialogs to open and save a file and to pick a folder, a date and a color.

![Pickers](images/pages/input-pickers.gif)

```python
return m, fx.pick_file(".", on_pick=opened)       # opened(m, Path); only_dirs=True
return m, fx.pick_file(".", save=True, name="notes.txt", on_pick=saved)  # asks first
return m, fx.pick_date(on_pick=dated, on_cancel=cancelled)  # dated(m, date)
return m, fx.pick_color("#7aa2f7", on_pick=colored)         # colored(m, "#rrggbb")
```

Names in the sample: .

The whole page: [tuitela/demo/pages/input/pickers.py](../tuitela/demo/pages/input/pickers.py).

## Input extras

Input extras: a Calendar drawn for a fixed month and one without arrows, a TextArea that wraps, Tags and a
Select that tell the page what changed, and a ModalEditor with no line numbers and no status line, wrapping its
lines.

![Input extras](images/pages/input-input-extras.gif)

```python
Calendar(2026, 1, selected=15, today=date(2026, 1, 8))    # a fixed month, drawn only
Calendar(m.day, nav=False)               # a CalendarState, without the « ‹ › » arrows
TextArea(m.notes, wrap=True, on_change=changed)          # changed(m, text)
Tags(m.tags, placeholder="add a label…", on_change=tagged)       # tagged(m, tags)
Select(m.mode, on_change=mode_changed)                   # mode_changed(m, option)
ModalEditor(m.editor, line_numbers=False, status=False, wrap=True)
```

Names in the sample: `Calendar`, `ModalEditor`, `Select`, `Tags`, `TextArea`.

The whole page: [tuitela/demo/pages/input/extras.py](../tuitela/demo/pages/input/extras.py).
