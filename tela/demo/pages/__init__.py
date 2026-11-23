"""The demo pages, in menu order. Each module exports a PAGE."""

from __future__ import annotations

from . import (
    animations,
    async_data,
    autocomplete,
    charts,
    choices,
    component,
    controls,
    dashboard,
    diagrams,
    dialogs,
    dragdrop,
    editing,
    effects,
    events,
    fields,
    files,
    finder,
    form,
    forms_extra,
    graphics,
    jsonview,
    layout,
    layout_extra,
    lists,
    log,
    markdown,
    modal_editor,
    nodes,
    panes,
    pickers,
    selection,
    table,
    tabs,
    terminal,
    text,
    themes,
    timers,
    tools,
    validation,
    widgets,
    workers,
)

PAGES = tuple(m.PAGE for m in (
    text, layout, layout_extra, component, panes,             # Basics
    form, forms_extra, fields, editing, modal_editor, validation, autocomplete, controls, choices, pickers,   # Input
    lists, table, tabs, files, finder, jsonview, markdown,      # Data
    charts, graphics, diagrams, nodes, timers, animations, effects, widgets, dashboard,     # Visual
    dialogs, dragdrop, selection, async_data, workers, terminal, tools, themes, log, events,           # App
))
