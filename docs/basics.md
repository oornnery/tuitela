# Basics

The Basics pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code behind it.

[Back to the gallery](README.md) · **Basics** · [Input](input.md) · [Data](data.md) · [Visual](visual.md) · [App](app.md)

## Text

Text: styled spans, markup, theme colors, wrapping (w switches it) and alignment (a).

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

Layout: Row/Col with grow, percentage and alignment (a switches it); Grid with sizes and spans; Fit; Box and
Panel.

![Layout](images/pages/basics-layout.svg)

```python
Row(Box("a", grow=1), Box("b", grow=2), Box("c", width="20%"), gap=1)
Row(a, b, align="center")   Col(a, b, gap=1)   Fit({0: narrow, 100: wide})  # by width
Grid(Span(a, cols=2), b, c, columns="1fr 1fr 16")    Grid(*cards, min_cell=24)
```

Names in the sample: `Box`, `Col`, `Fit`, `Grid`, `Row`, `Span`.

The whole page: [tuitela/demo/pages/basics/layout.py](../tuitela/demo/pages/basics/layout.py).

## Layout extras

More layout: wrap, padding, Align, the title and the subtitle of a Box on the side `t` picks, a dim Panel and a
filled one, a sliding drawer (Align slide) and a Table with draggable rows.

![Layout extras](images/pages/basics-layout-extras.gif)

```python
Wrap(*chips, gap=1)   Box(child, padding=(1, 2))   Align(child, "right", "bottom")
Center(child)                        # Align(child, "center", "middle")
Box(child, border=True, title="title", title_align="center")    Panel(child, dim=True)
Panel(child, title="Files", subtitle="9 of 459")    Panel(child, style="on $surface")
Layers(page, Align(menu, "left", slide=m.slide))   # Tween(0, 1, frames=12).started()
Table(m.tasks)      # tasks: TableState(cols, rows, draggable=True): drag the rows
```

Names in the sample: `Align`, `Box`, `Center`, `Layers`, `Panel`, `Table`, `Wrap`.

The whole page: [tuitela/demo/pages/basics/placement.py](../tuitela/demo/pages/basics/placement.py).

## Alignment

Alignment: where a Row or a Col puts its children, switched by key. `align` on the cross axis (a), `justify` on
the main one (j: the room the children leave free), and `min_height` and `max_height` as limits of a height, as
`min_width` and `max_width` are of a width.

![Alignment](images/pages/basics-alignment.svg)

```python
Col(a, b, align="center")          # "stretch" (the default), "start", "center", "end"
Row(a, b, c, justify="between")    # "start", "center", "end", "between", "around",
Col(a, b, justify="end")           # "evenly": where the room the children leave goes
Panel(rows, grow=1, max_height=6)  # min_height and max_height, as for the width
Stack(a, b, align="center")        # what Row and Col are: alone, a column
```

Names in the sample: `Col`, `Panel`, `Row`, `Stack`.

The whole page: [tuitela/demo/pages/basics/align.py](../tuitela/demo/pages/basics/align.py).

## Boxes

Boxes: one Box and one Panel of each kind, their options switched by a key: the style of the title and the
subtitle of a Box (t), the border of a Panel (b), its highlight pinned on or off (f), a callout (a Panel by kind, k)
and a badge (a Text by variant, v); and a panel as wide as its text beside one that fills the row with a color.

![Boxes](images/pages/basics-boxes.gif)

```python
Box(child, border=True, title="title", title_style="italic $warning")
Panel(child, title="Files", subtitle="9 of 459", subtitle_style="$primary")
Panel(child, border="double")      Panel(child, border=False)   # rounded, heavy, …
Panel(child, focused=True)         # pinned; left out, the App's focus decides
Row(Panel(a), Panel(b, style="on $surface", grow=1))    # fits its text; fills the row
Panel(child, title="Warning", kind="warning")   # a callout: info, success, error
Text("new", badge="success")     # a chip: default, primary, warning, error
```

Names in the sample: `Box`, `Panel`, `Row`, `Text`.

The whole page: [tuitela/demo/pages/basics/boxes.py](../tuitela/demo/pages/basics/boxes.py).

## Looks

Looks: the widgets that have two, drawn once: `s` switches them between the plain look and `solid=True` (blocks
of color): Button, Checkbox, Switch, RadioGroup, Slider, Stepper, Tabs, Header and Footer. `look.set(solid=True)`
makes the blocks the default of every widget, the buttons of the dialogs included.

![Looks](images/pages/basics-looks.gif)

```python
Button("Save", solid=m.solid)     Checkbox(m.on, "sound", solid=True)
Switch(m.on, solid=True)       Slider(m.volume, solid=True)      # ON · █████░░░ 40
RadioGroup(SIZES, m.size, solid=True)
Stepper(STEPS, m.step, solid=True)     Tabs(labels, m.tab, solid=True)
Header("app", "3 tasks", solid=True)   Footer(solid=True)    # bars from edge to edge
look.set(solid=True)   # the default of every widget that does not say; dialogs too
```

Names in the sample: `Button`, `Checkbox`, `Footer`, `Header`, `RadioGroup`, `Slider`, `Stepper`, `Switch`, `Tabs`.

The whole page: [tuitela/demo/pages/basics/looks.py](../tuitela/demo/pages/basics/looks.py).

## Frame

Frame: Header, Footer and Help (the lines around an app), a Rule whose border and title switch by key (the line
of a border or any character), Dock (edges around a body), Spacer and Clock.

![Frame](images/pages/basics-frame.gif)

```python
Header("app", "3 tasks", right="v1.2", busy=m.saving, clock=True)   # clock="%H:%M"
Footer()                      # the app's shortcuts and the focused widget's keys
Footer([("ctrl+s", "save")], "main", "v1.2", gap=4)    # what goes at the right
Help(pairs, wrap=False)       # the same line of keys, anywhere; cut, not wrapped
Rule()   Rule("part", align="center")   Rule(border="heavy")   Rule(char="═")
Dock(body, top=bar, bottom=Footer(), left=menu)   # the edges keep their size
Row(Text("left"), Spacer(), Clock())     # a Spacer takes the free columns
```

Names in the sample: `Clock`, `Dock`, `Footer`, `Header`, `Help`, `Row`, `Rule`, `Spacer`, `Text`.

The whole page: [tuitela/demo/pages/basics/frame.py](../tuitela/demo/pages/basics/frame.py).

## Scrolling

Scrolling: a Viewport that scrolls by itself, one whose position lives in the model, one anchored at the bottom
with no scrollbar and one scrolled sideways; a vertical SplitPane and a Tooltip shown by a value, not by the
pointer.

![Scrolling](images/pages/basics-scrolling.gif)

```python
Viewport(child)                    # scrolls by itself: the wheel, pgup/pgdn, home/end
Viewport(child, m.offset)          # the position lives in the model
Viewport(child, m.offset, anchor="bottom", scrollbar=False)   # 0 shows the end: a log
Viewport(table, x=m.x)             # sideways: the child keeps its own width
SplitPane(top, bottom, m.split, vertical=True)  # SplitPaneState(0.5, vertical=True)
Tooltip(child, "saved", show=m.saved)              # shown by a value, not the pointer
```

Names in the sample: `SplitPane`, `Tooltip`, `Viewport`.

The whole page: [tuitela/demo/pages/basics/scroll.py](../tuitela/demo/pages/basics/scroll.py).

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

Names in the sample: `Panel`, `Sparkline`, `Text`.

The whole page: [tuitela/demo/pages/basics/component.py](../tuitela/demo/pages/basics/component.py).

## Custom widgets

Custom widgets: a Node draws itself (`_measure` and `_render`); a Widget also takes keys and clicks and answers
with events, which the App hands to `on_<event>`. Here a Level bar (a Node) and a star Rating (a Widget over a plain
int).

![Custom widgets](images/pages/basics-custom-widgets.gif)

```python
class Level(Node):                               # only draws
    def _measure(self, max_w): return max_w, 1
    def _render(self, buf, rect):
        filled = "█" * round(rect.w * self.share)
        buf.put(rect.x, rect.y, filled, self.style.cell, rect)

class Rating(Widget):                            # takes keys (and clicks) too
    def __init__(self, stars, *, on_change=None, key=None, **layout):
        super().__init__(key=key, on={"change": on_change}, **layout)
        self.stars = stars
    def handles(self, msg): return getattr(msg, "name", None) in ("left", "right")
    def react(self, msg):                        # no state of its own: an event
        return None, (("change", self.stars + (1 if msg.name == "right" else -1)),)

Rating(m.taste, on_change=set_taste)             # set_taste(m, stars)
```

Names in the sample: .

The whole page: [tuitela/demo/pages/basics/custom.py](../tuitela/demo/pages/basics/custom.py).

## Panes

Panes: menu bar with submenus, draggable SplitPane, Tooltip, a Clickable with a tip and context menu.

![Panes](images/pages/basics-panes.gif)

```python
bar: MenuState = MenuState(items=[("File", [("Export", ["PNG"])])], horizontal=True)
Menu(m.bar, on_pick=run)          # run(m, label)
SplitPane(a, b, m.split)          # drag the divider, or ctrl+←/→
Tooltip(Button("Actions", on_click=actions), "opens the menu")   # on hover
Clickable(Text("✕"), on_click=cleared, tip="clear")   # never takes the focus
return m, fx.menu(["Open", ("Copy", "ctrl+c"), None, "Quit"], on_pick=run, at=(x, y))
```

Names in the sample: `Button`, `Clickable`, `Menu`, `MenuState`, `Quit`, `SplitPane`, `Text`, `Tooltip`.

The whole page: [tuitela/demo/pages/basics/panes.py](../tuitela/demo/pages/basics/panes.py).
