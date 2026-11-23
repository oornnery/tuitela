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
    events,
    fields,
    files,
    form,
    graphics,
    jsonview,
    layout,
    lists,
    log,
    markdown,
    panes,
    pickers,
    table,
    tabs,
    text,
    themes,
    timers,
    validation,
    widgets,
    workers,
)

PAGES = tuple(m.PAGE for m in (
    text, layout, component, panes,             # Basics
    form, fields, editing, validation, autocomplete, controls, choices, pickers,   # Input
    lists, table, tabs, files, jsonview, markdown,      # Data
    charts, graphics, diagrams, timers, animations, widgets, dashboard,     # Visual
    dialogs, dragdrop, async_data, workers, themes, log, events,           # App
))
