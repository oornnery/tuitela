# Visual

The Visual pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code behind it.

[Back to the gallery](README.md) · [Basics](basics.md) · [Input](input.md) · [Data](data.md) · **Visual** · [App](app.md)

## Charts

Charts: Progress (with smooth animation and gradient), Sparkline, BarChart and spinners.

![Charts](images/pages/visual-charts.svg)

```python
Progress(m.value, label=True)      Progress(0.8, gradient=("$primary", "$success"))
Progress(0.45, stack=((0.25, "$warning"), (0.1, "$secondary")))   # used, cache, free
@update.every(0.08)        # new data; approach(m.value, target) eases toward it
Sparkline(values, maximum=1)   BarChart([("mon", 40), ("tue", 72)])   Spinner()
```

Names in the sample: `BarChart`, `Progress`, `Sparkline`, `Spinner`.

The whole page: [tuitela/demo/pages/visual/charts.py](../tuitela/demo/pages/visual/charts.py).

## Graphics

Graphics: animated Canvas, Plot (line, points and bars), QRCode, Pixels and Image.

![Graphics](images/pages/visual-graphics.svg)

```python
Canvas(40, 10).circle(40, 20, 12, "$muted").line(0, 0, 79, 39, "$primary")
Plot().line(xs, ys, label="sin").scatter(xs, zs)   Plot().bars(values, names)
QRCode(m.text.value)    Pixels("#.#", {"#": "$error", ".": None})   Image(bmp)
```

Names in the sample: `Canvas`, `Image`, `Pixels`, `Plot`, `QRCode`.

The whole page: [tuitela/demo/pages/visual/graphics.py](../tuitela/demo/pages/visual/graphics.py).

## Diagrams

Diagrams written as text: flowchart and sequence, redrawn while you type.

![Diagrams](images/pages/visual-diagrams.svg)

```python
Diagram("""
flow right
  A[Start] --> B{Decision}
  B -->|yes| C(Process)
""", selected=m.node, on_select=mark)     # mark(m, "B"): a click or ←/→ and enter
Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b"))   # the same, in code
Sequence(("Client", "API")).message("Client", "API", "GET")
```

Names in the sample: `Diagram`, `Graph`, `GraphEdge`, `GraphNode`, `Sequence`.

The whole page: [tuitela/demo/pages/visual/diagrams.py](../tuitela/demo/pages/visual/diagrams.py).

## Node editor

Node editor: boxes with ports, wires dragged from an output to an input, keyboard wiring.

![Node editor](images/pages/visual-node-editor.svg)

```python
boxes = (NodeBox("a", outputs=("out",)), NodeBox("b", at=(20, 0), inputs=("in",)))
editor = NodeEditorState(boxes=boxes).connect(Wire("a", "out", "b", "in"))
NodeEditor(m.editor, on_change=changed, height=16)     # changed(m, Edit)
m.editor.change            # Edit("connected", wire=...)
m.editor.order()           m.editor.arranged()
```

Names in the sample: `NodeBox`, `NodeEditor`, `NodeEditorState`, `Wire`.

The whole page: [tuitela/demo/pages/visual/nodes.py](../tuitela/demo/pages/visual/nodes.py).

## Timers

Timers: a stopwatch and a countdown (TimerState) that count by themselves, on_done, Gauge and Heatmap.

![Timers](images/pages/visual-timers.svg)

```python
watch: TimerState = TimerState()     timer: TimerState = TimerState(10)  # model
m.set(watch=m.watch.toggle())         # start/pause; .reset(); no ticks in the model
Timer(m.watch, big=True)             Timer(m.timer, on_done=ring)   # ring(m) at 0
Gauge(m.timer.ratio(), label="elapsed")      Heatmap({date(2024, 1, 1): 3})
```

Names in the sample: `Gauge`, `Heatmap`, `Timer`, `TimerState`.

The whole page: [tuitela/demo/pages/visual/timers.py](../tuitela/demo/pages/visual/timers.py).

## Animations

Animations: Tween with easing, pulse, blend, typed text and BigText in a gradient, all on the App's clock.

![Animations](images/pages/visual-animations.svg)

```python
tween = Tween(0, 1, frames=40, ease=ease_out).started()    # in update
tween.at(buf)          # in a widget: the value now; asks for the next frame by itself
blend("$primary", "$secondary", pulse(frame_now(buf, 30), 40))   # breathing color
Reveal("typed text")       Timer(m.clock, big=True, colors=("$primary", "$secondary"))
```

Names in the sample: `blend`, `frame_now`, `pulse`, `Reveal`, `Timer`, `Tween`.

The whole page: [tuitela/demo/pages/visual/animations.py](../tuitela/demo/pages/visual/animations.py).

## Effects

Effects: text reveal and decode, matrix rain, snow and fireworks, each behind a card; all play by themselves.

![Effects](images/pages/visual-effects.svg)

```python
Reveal("Hello", speed=2)        Reveal("ACCESS GRANTED", decode=True, on_done=unlock)
Rain()   Snow()   Fireworks()               # play by themselves on the App's clock
Snow(content=Panel(card))                   # or Layers(Snow(), card)
```

Names in the sample: `Fireworks`, `Panel`, `Rain`, `Reveal`, `Snow`.

The whole page: [tuitela/demo/pages/visual/effects.py](../tuitela/demo/pages/visual/effects.py).

## Logo

Logo: big pixel letters that appear pixel by pixel, in the wide or small font, with a subtitle and rain.

![Logo](images/pages/visual-logo.svg)

```python
Logo("myapp", subtitle="v1.0", rain=True)        # plays by itself on the App's clock
Logo("myapp", font=SMALL, reveal=12)    # tuitela.render.font: WIDE, SMALL
Logo("myapp", hold=1.5, on_done=enter)           # a splash screen: enter(m) once read
```

Names in the sample: `Logo`.

The whole page: [tuitela/demo/pages/visual/logo.py](../tuitela/demo/pages/visual/logo.py).

## BigText

BigText: block letters for numbers and short words, in one style or a gradient per column.

![BigText](images/pages/visual-bigtext.svg)

```python
BigText("12:45")                                 # style="$primary" by default
BigText("done", style="$success")
BigText("42%", colors=("$primary", "$secondary", "$warning"))   # gradient per column
```

Names in the sample: `BigText`.

The whole page: [tuitela/demo/pages/visual/bigtext.py](../tuitela/demo/pages/visual/bigtext.py).

## Widgets+

Widgets+: braille LineChart, clickable Calendar and Diff.

![Widgets+](images/pages/visual-widgets.svg)

```python
LineChart([cpu, mem], colors=("$primary", "$secondary"))
Calendar(m.day, on_pick=set_due)   # DateState: arrows, pgup/pgdn, { }, t
Diff(before, after)
```

Names in the sample: `Calendar`, `Diff`, `LineChart`.

The whole page: [tuitela/demo/pages/visual/widgets.py](../tuitela/demo/pages/visual/widgets.py).

## Dashboard

Dashboard: a Grid of cards with live data and sections that open and close.

![Dashboard](images/pages/visual-dashboard.svg)

```python
Grid(*cards, columns=4, gap=1)
Collapsible("Services", table, open=m.services, summary="4 items")  # CollapsibleState
@update.every(0.08)       # new samples for the sparklines
```

Names in the sample: `Collapsible`, `Grid`.

The whole page: [tuitela/demo/pages/visual/dashboard.py](../tuitela/demo/pages/visual/dashboard.py).
