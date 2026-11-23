"""As páginas do demo, na ordem do menu. Cada módulo exporta um PAGE."""

from __future__ import annotations

from . import (
    animations, autocomplete, charts, component, controls, dashboard, dialogs, events, fields, files, form, jsonview,
    layout, lists, log, markdown, table, tabs, text, themes, validation, widgets,
)

PAGES = tuple(m.PAGE for m in (
    text, layout, component,                    # Básico
    form, fields, validation, autocomplete, controls,   # Entrada
    lists, table, tabs, files, jsonview, markdown,      # Dados
    charts, animations, widgets, dashboard,     # Visual
    dialogs, themes, log, events,               # App
))
