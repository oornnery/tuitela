"""Styles shared by widgets of several folders: the selected row and the selected text."""

from __future__ import annotations

from ..render.style import Style

SELECTED = Style(fg="$bg", bg="$primary", bold=True)  # the selected row of a list or table
SELECTED_TEXT = Style(fg="$bg", bg="$primary")  # a selected span of text (Input, TextArea, ModalEditor)
