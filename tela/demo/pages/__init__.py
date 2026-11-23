"""As páginas do demo, na ordem do menu. Cada módulo exporta um PAGE."""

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
)

PAGES = tuple(m.PAGE for m in (
    text, layout, component, panes,             # Básico
    form, fields, editing, validation, autocomplete, controls, choices, pickers,   # Entrada
    lists, table, tabs, files, jsonview, markdown,      # Dados
    charts, graphics, diagrams, timers, animations, widgets, dashboard,     # Visual
    dialogs, dragdrop, async_data, themes, log, events,           # App
))
