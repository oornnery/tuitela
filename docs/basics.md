# Basics

The Basics pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code behind it.

[Back to the gallery](README.md) · **Basics** · [Input](input.md) · [Data](data.md) · [Visual](visual.md) · [App](app.md)

## Text

Text: styled spans, markup, theme colors, wrapping and alignment.

![Text](images/pages/basics-text.svg)

```python
Text(("bold", "bold"), " normal ", ("struck", "strike $muted"))
markup("[bold $primary]markup[/] with [$success]colors[/]")
Style(fg="$error", italic=True) | "underline"      # combines styles
Text(long, wrap=False)     Text("total", align="right")     # one line, cut; align
```

Names in the sample: `markup`, `Style`, `Text`.

The whole page: [tuitela/demo/pages/basics/text.py](../tuitela/demo/pages/basics/text.py).

## Layout

Layout: Row/Col with grow, percentage and alignment; Grid with sizes and spans; Fit; borders; Panel.

![Layout](images/pages/basics-layout.svg)

```python
Row(Box("a", grow=1), Box("b", grow=2), Box("c", width="20%"), gap=1)
Row(a, b, align="center")   Col(a, b, gap=1)   Fit({0: narrow, 100: wide})  # by width
Grid(Span(a, cols=2), b, c, columns="1fr 1fr 16")    Grid(*cards, min_cell=24)
```

Names in the sample: `Box`, `Col`, `Fit`, `Grid`, `Row`, `Span`.

The whole page: [tuitela/demo/pages/basics/layout.py](../tuitela/demo/pages/basics/layout.py).

## Layout extras

More layout: wrap, padding, Align, the title and the subtitle of a Box on each side, a dim Panel and a filled
one, a sliding drawer (Align slide) and a Table with draggable rows.

![Layout extras](images/pages/basics-layout-extras.svg)

```python
Wrap(*chips, gap=1)   Box(child, padding=(1, 2))   Align(child, "right", "bottom")
Center(child)                        # Align(child, "center", "middle")
Box(child, border=True, title="title", title_align="center")    Panel(child, dim=True)
Panel(child, title="Files", subtitle="9 of 459")    # on the bottom border
Panel(child, title="filled", style="on $surface")   # a block of color
Layers(page, Align(menu, "left", slide=m.slide))   # Tween(0, 1, frames=12).started()
Table(m.tasks)      # tasks: TableState(cols, rows, draggable=True): drag the rows
```

Names in the sample: `Align`, `Box`, `Center`, `Layers`, `Panel`, `Table`, `Wrap`.

The whole page: [tuitela/demo/pages/basics/placement.py](../tuitela/demo/pages/basics/placement.py).

## Frame

Frame: Header, Footer and Help (the lines around an app), Rule in its variations, Dock (edges around a body),
Spacer and Clock.

![Frame](images/pages/basics-frame.svg)

```python
Header("app", "3 tasks", right="v1.2", busy=m.saving, clock=True)   # clock="%H:%M"
Footer()                      # the app's shortcuts and the focused widget's keys
Footer([("ctrl+s", "save")], "v1.2")     Help(pairs)      # the same line, anywhere
Rule()     Rule("section")     Rule("double", char="═", style="$primary")
Dock(body, top=bar, bottom=Footer(), left=menu)   # the edges keep their size
Row(Text("left"), Spacer(), Clock())     # a Spacer takes the free columns
```

Names in the sample: `Clock`, `Dock`, `Footer`, `Header`, `Help`, `Row`, `Rule`, `Spacer`, `Text`.

The whole page: [tuitela/demo/pages/basics/frame.py](../tuitela/demo/pages/basics/frame.py).

## Components

Custom components: a class with build() that returns the node tree, or yields it.

![Components](images/pages/basics-components.svg)

```python
class Stat(Component):
    def __init__(self, title, value, **layout):
        super().__init__(**layout)
        self.title, self.value = title, value

    def build(self):
        return Panel(Text(self.value, style="bold"), title=self.title)


class Trend(Component):                   # the same, written with yield
    def build(self):
        with Panel(title=self.title):
            yield Text(self.value, style="bold")
            if self.history:
                yield Sparkline(self.history)
```

Names in the sample: `Component`, `Panel`, `Sparkline`, `Text`.

The whole page: [tuitela/demo/pages/basics/component.py](../tuitela/demo/pages/basics/component.py).

## Panes

Panes: menu bar with submenus, draggable SplitPane, Tooltip, a Clickable with a tip and context menu.

![Panes](images/pages/basics-panes.svg)

```python
bar: MenuState = MenuState(items=[("File", [("Export", ["PNG"])])], horizontal=True)
Menu(m.bar, on_pick=run)          # run(m, label)
SplitPane(a, b, m.split)          # drag the divider, or ctrl+←/→
Tooltip(Button("Actions", on_click=actions), "opens the menu")   # on hover
Clickable(Text("✕"), on_click=cleared, tip="clear")   # never takes the focus
return m, menu(["Open", ("Copy", "ctrl+c"), None, "Delete"], on_pick=run, at=(x, y))
```

Names in the sample: `Button`, `Clickable`, `Menu`, `menu`, `MenuState`, `SplitPane`, `Text`, `Tooltip`.

The whole page: [tuitela/demo/pages/basics/panes.py](../tuitela/demo/pages/basics/panes.py).
