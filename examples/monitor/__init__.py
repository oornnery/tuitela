"""System monitor: CPU (total and per core), memory, swap, disks, network, load, temperatures and processes, live.

    uv run python examples/monitor

  probe.py    reads /proc and /sys (simulated numbers where they do not exist); runs in a thread
  state.py    the model and what two readings in a row give (usage, rates, process rows, the process tree)
  update.py   the timer, the keys and the callbacks
  view.py     one panel per metric, each with the chart that fits it, over a sortable, filterable process table

Shows: `@update.every` timer that a pause switch stops, a cmd in a thread, LineChart, Sparkline, stacked Progress,
a Fit that picks the panels' Grid by the width, a Table over a TableState with a filter and a tree view, and confirm
dialogs before a process gets a signal.
"""
