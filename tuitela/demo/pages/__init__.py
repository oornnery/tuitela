"""The demo pages, in menu order, grouped in one folder per menu group. Each module exports a PAGE."""

from __future__ import annotations

from .app import async_data, dialogs, dragdrop, events, log, selection, terminal, themes, tools, workers
from .basics import component, layout, layout_extra, panes, text
from .data import files, finder, jsonview, lists, markdown, table, tabs
from .input import (
    autocomplete,
    choices,
    controls,
    editing,
    fields,
    form,
    forms_extra,
    modal_editor,
    pickers,
    validation,
)
from .visual import animations, charts, dashboard, diagrams, effects, graphics, nodes, timers, widgets

PAGES = tuple(m.PAGE for m in (
    text, layout, layout_extra, component, panes,             # Basics
    form, forms_extra, fields, editing, modal_editor, validation, autocomplete, controls, choices, pickers,   # Input
    lists, table, tabs, files, finder, jsonview, markdown,      # Data
    charts, graphics, diagrams, nodes, timers, animations, effects, widgets, dashboard,     # Visual
    dialogs, dragdrop, selection, async_data, workers, terminal, tools, themes, log, events,           # App
))
