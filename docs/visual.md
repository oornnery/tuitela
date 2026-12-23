# Visual

The Visual pages of the demo (`uv run tuitela`): what each one shows, how it looks and the code behind it.

[Back to the gallery](README.md) · [Basics](basics.md) · [Input](input.md) · [Data](data.md) · **Visual** · [App](app.md)

## Charts

Charts: Progress (with smooth animation, gradient, a stack, and a look that changes with a key), Sparkline,
BarChart and a Spinner whose kind changes with a key.

![Charts](images/pages/visual-charts.gif)

```python
Progress(m.value, label=True)      Progress(0.8, gradient=("$primary", "$success"))
Progress(0.45, stack=((0.25, "$warning"), (0.1, "$secondary")))   # used, cache, free
Progress(0.6, look="line")    Progress(0.6, look="segments")   # look="bar" by default
@update.every(0.08)        # new data; approach(m.value, target) eases toward it
Sparkline(values, maximum=1)   BarChart([("mon", 40)], format="{:.0f}%")   Spinner()
Spinner(kind="arc")   # also "line", "circle", "bounce", "grow", "pulse", "clock"
```

Names in the sample: `BarChart`, `Progress`, `Sparkline`, `Spinner`.

The whole page: [tuitela/demo/pages/visual/charts.py](../tuitela/demo/pages/visual/charts.py).

## Chart options

Chart options, each switched live with a key on one chart: the colors of a Heatmap, a LineChart without its axis
labels, a Plot with its own limits and no legend, the three modes of a Canvas; and the protocol of an Image.

![Chart options](images/pages/visual-chart-options.gif)

```python
Heatmap(grid, colors=("$surface", "$primary"))       # from the least to the most
Plot("zoom", xlim=(2, 6), ylim=(-0.5, 1.2), legend=False).line(xs, ys)
Canvas(18, 3, mode="block").fill_rect(0, 0, 6, 6, "$success")    # "braille", "char"
LineChart([a, b], legend=("a", "b"), format="{:.0f}%")  Image(bitmap, protocol="auto")
```

Names in the sample: `Canvas`, `Heatmap`, `Image`, `LineChart`, `Plot`.

The whole page: [tuitela/demo/pages/visual/options.py](../tuitela/demo/pages/visual/options.py).

## Graphics

Graphics: animated Canvas, Plot (line, points and bars), QRCode, Pixels and Image.

![Graphics](images/pages/visual-graphics.gif)

```python
Canvas(40, 10).circle(40, 20, 12, "$muted").line(0, 0, 79, 39, "$primary")
Plot().line(xs, ys, label="sin").scatter(xs, zs)   Plot().bars(values, names)
QRCode(m.text.value)    Pixels("#.#", {"#": "$error", ".": None})   Image(bmp)
Image("photo.png", protocol="auto")    # kitty, iTerm2 or sixel pixels, else blocks
```

Names in the sample: `Canvas`, `Image`, `Pixels`, `Plot`, `QRCode`.

The whole page: [tuitela/demo/pages/visual/graphics.py](../tuitela/demo/pages/visual/graphics.py).

## Diagrams

Diagrams written as text (flowchart and sequence, redrawn while you type) or built in code: a Graph drawn by
GraphView and a Sequence drawn by SequenceView, also as a SIP call that grows, in the compact form: mark a step to
read its message, and show the address and the codec of its SDP under the arrow.

![Diagrams](images/pages/visual-diagrams.gif)

```python
Diagram("""
flow right
  A[Start] --> B{Decision}
  B -->|yes| C(Process)
""", selected=m.node, on_pick=mark)     # mark(m, "B"): a click or ←/→ and enter
GraphView(Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b")))  # in code
seq = Sequence(("Client", "API")).message("Client", "API", "GET", aside="+0.213")
SequenceView(seq, compact=True, selected_step=m.step, on_pick_step=pick)
```

Names in the sample: `Diagram`, `Graph`, `GraphEdge`, `GraphNode`, `GraphView`, `Sequence`, `SequenceView`.

The whole page: [tuitela/demo/pages/visual/diagrams.py](../tuitela/demo/pages/visual/diagrams.py).

## Node editor

Node editor: boxes with ports, wires dragged from an output to an input, keyboard wiring, and a callback for
every change or for each kind of it.

![Node editor](images/pages/visual-node-editor.gif)

```python
boxes = (NodeBox("a", outputs=("out",)), NodeBox("b", at=(20, 0), inputs=("in",)))
editor = NodeEditorState(boxes=boxes).connect(Wire("a", "out", "b", "in"))
NodeEditor(m.editor, on_change=changed, height=16)     # changed(m, Edit)
NodeEditor(m.editor, on_connect=wired, on_disconnect=unwired, on_move=moved,
           on_remove=removed, on_refuse=refused)       # wired(m, wire)  moved(m, box)
m.editor.change            # Edit("connected", wire=...)
m.editor.order()           m.editor.arranged()
```

Names in the sample: `NodeBox`, `NodeEditor`, `NodeEditorState`, `Wire`.

The whole page: [tuitela/demo/pages/visual/nodes.py](../tuitela/demo/pages/visual/nodes.py).

## Timers

Timers: a stopwatch and a countdown (TimerState) that count by themselves, on_done, Gauge, Heatmap, and
Progress of tasks (Task) with their count, rate and ETA on the same clock.

![Timers](images/pages/visual-timers.gif)

```python
watch: TimerState = TimerState()     timer: TimerState = TimerState(10)  # model
m.set(watch=m.watch.toggle())         # start/pause; .reset(); no ticks in the model
Timer(m.watch, big=True)             Timer(m.timer, on_done=ring)   # ring(m) at 0
Gauge(m.timer.ratio(), label="elapsed")      Heatmap({date(2024, 1, 1): 3})
copy: Task = Task("copy", total=120)          m.set(copy=m.copy.advance(6))
Progress((m.copy, m.index), columns=("name", "bar", "count", "rate", "eta"))
```

Names in the sample: `Gauge`, `Heatmap`, `Progress`, `Task`, `Timer`, `TimerState`.

The whole page: [tuitela/demo/pages/visual/timers.py](../tuitela/demo/pages/visual/timers.py).

## Animations

Animations: a Tween whose easing changes with a key (and plays again), a Spring, pulse, blend, typed text and
BigText in a gradient, all on the App's clock.

![Animations](images/pages/visual-animations.gif)

```python
tween = Tween(0, 1, frames=40, ease="out").started()       # in update
tween.at(buf)          # in a widget: the value now; asks for the next frame by itself
spring = m.spring.to(1)    # in update: follows 1 with spring physics; spring.at(buf)
blend("$primary", "$secondary", pulse(frame_now(buf, 30), 40))   # breathing color
Reveal("typed text")       Timer(m.clock, big=True, colors=("$primary", "$secondary"))
```

Names in the sample: `blend`, `pulse`, `Reveal`, `Timer`, `Tween`.

The whole page: [tuitela/demo/pages/visual/animations.py](../tuitela/demo/pages/visual/animations.py).

## Effects

Effects: text reveal and decode, matrix rain, snow and fireworks, each behind a card; all play by themselves.

![Effects](images/pages/visual-effects.gif)

```python
Reveal("Hello", speed=2)        Reveal("ACCESS GRANTED", decode=True, on_done=unlock)
Rain()   Snow()   Fireworks()               # play by themselves on the App's clock
Snow(content=Panel(card))                   # or Layers(Snow(), card)
```

Names in the sample: `Fireworks`, `Panel`, `Rain`, `Reveal`, `Snow`.

The whole page: [tuitela/demo/pages/visual/effects.py](../tuitela/demo/pages/visual/effects.py).

## Effect variants

Effect variants: one ambient effect (Rain, Snow or Fireworks) whose color and density change live with a key, a
Logo in two colors at a fixed scale, a Reveal with no cursor, one that decodes from its own seed, and a Shimmer in
other colors. Enter plays them again.

![Effect variants](images/pages/visual-effect-variants.gif)

```python
Rain(color="$primary", density=1.0)     Snow(color="$secondary", density=0.8)
Fireworks(density=1.0)                  # more bursts at a time (0 to 1)
Logo("hi tui", colors=("$error", "$warning"), scale=1)     # scale: cells per pixel
Reveal("typed", cursor=False)           Reveal("decoded", decode=True, seed=7)
Shimmer("loading…", base="$primary", glow="$warning")
```

Names in the sample: `Fireworks`, `Logo`, `Rain`, `Reveal`, `Shimmer`, `Snow`.

The whole page: [tuitela/demo/pages/visual/variants.py](../tuitela/demo/pages/visual/variants.py).

## Logo

Logo: big pixel letters that appear pixel by pixel, in the wide or small font, with a subtitle and rain.

![Logo](images/pages/visual-logo.gif)

```python
Logo("myapp", subtitle="v1.0", rain=True)        # plays by itself on the App's clock
Logo("myapp", font=SMALL, reveal=12)    # tuitela.render.font: WIDE, SMALL
Logo("myapp", hold=1.5, on_done=enter)           # a splash screen: enter(m) once read
```

Names in the sample: `Logo`.

The whole page: [tuitela/demo/pages/visual/logo.py](../tuitela/demo/pages/visual/logo.py).

## BigText

BigText: block letters for numbers and short words, in one style or a gradient per column.

![BigText](images/pages/visual-bigtext.gif)

```python
BigText("12:45")                                 # style="$primary" by default
BigText("done", style="$success")
BigText("42%", colors=("$primary", "$secondary", "$warning"))   # gradient per column
```

Names in the sample: `BigText`.

The whole page: [tuitela/demo/pages/visual/bigtext.py](../tuitela/demo/pages/visual/bigtext.py).

## Widgets+

Widgets+: braille LineChart, clickable Calendar and Diff.

![Widgets+](images/pages/visual-widgets.gif)

```python
LineChart([cpu, mem], colors=("$primary", "$secondary"))
Calendar(m.day, on_pick=set_due)   # CalendarState: arrows, pgup/pgdn, { }, t
Diff(before, after)
```

Names in the sample: `Calendar`, `Diff`, `LineChart`.

The whole page: [tuitela/demo/pages/visual/widgets.py](../tuitela/demo/pages/visual/widgets.py).

## Dashboard

Dashboard: a Grid of cards with live data and sections that open and close.

![Dashboard](images/pages/visual-dashboard.gif)

```python
Grid(*cards, columns=4, gap=1)
Collapsible("Services", table, open=m.services, summary="4 items")  # CollapsibleState
@update.every(0.08)       # new samples for the sparklines
```

Names in the sample: `Collapsible`, `Grid`.

The whole page: [tuitela/demo/pages/visual/dashboard.py](../tuitela/demo/pages/visual/dashboard.py).
