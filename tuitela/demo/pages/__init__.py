"""The demo pages, in menu order, grouped in one folder per menu group. Each module exports a PAGE."""

from __future__ import annotations

from .app import (
    dialogs,
    dragdrop,
    events,
    layers,
    layouts,
    loading,
    log,
    overlay,
    scope,
    screens,
    selection,
    settings,
    shell,
    terminal,
    themes,
    tools,
    workers,
)
from .basics import align, boxes, component, custom, frame, layout, looks, panes, placement, scroll, text
from .data import code, collapsible, files, finder, jsonview, lists, logs, markdown, table, tabs
from .data import extras as data_extras
from .input import (
    autocomplete,
    buttons,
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
from .input import extras as input_extras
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
    options,
    timers,
    variants,
    widgets,
)

PAGES = tuple(m.PAGE for m in (
    text, layout, placement, align, boxes, looks, frame, scroll, component, custom, panes,  # Basics
    form, buttons, declarative, fields, editing, modal, validation, autocomplete, controls, choices, pairs,  # Input
    pickers, input_extras,
    lists, table, tabs, files, finder, jsonview, markdown, code, logs, collapsible, data_extras,  # Data
    charts, options, graphics, diagrams, nodes, timers, animations, effects, variants, logo, bigtext, widgets,  # Visual
    dashboard,
    dialogs, settings, screens, scope, layers, dragdrop, selection, loading, overlay, workers, terminal, tools,  # App
    shell, layouts,
    themes,
    log, events,
))
