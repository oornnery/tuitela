"""The demo pages, in menu order, grouped in one folder per menu group. Each module exports a PAGE."""

from __future__ import annotations

from .app import (
    dialogs,
    dragdrop,
    events,
    loading,
    log,
    overlay,
    screens,
    selection,
    settings,
    terminal,
    themes,
    tools,
    workers,
)
from .basics import component, layout, panes, placement, text
from .data import collapsible, files, finder, jsonview, lists, logs, markdown, table, tabs
from .input import (
    autocomplete,
    choices,
    controls,
    declarative,
    editing,
    fields,
    form,
    modal,
    pairs,
    pickers,
    validation,
)
from .visual import (
    animations,
    bigtext,
    charts,
    dashboard,
    diagrams,
    effects,
    graphics,
    logo,
    nodes,
    timers,
    widgets,
)

PAGES = tuple(m.PAGE for m in (
    text, layout, placement, component, panes,             # Basics
    form, declarative, fields, editing, modal, validation, autocomplete, controls, choices, pairs, pickers,   # Input
    lists, table, tabs, files, finder, jsonview, markdown, logs, collapsible,      # Data
    charts, graphics, diagrams, nodes, timers, animations, effects, logo, bigtext, widgets, dashboard,  # Visual
    dialogs, settings, screens, dragdrop, selection, loading, overlay, workers, terminal, tools, themes, log,  # App
    events,
))
