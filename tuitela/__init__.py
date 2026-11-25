"""tuitela: a Python TUI with the Elm architecture, themes, components and diff-based rendering."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

# `render` is both a function and the name of a subpackage: bind the function now, or the first import of
# the subpackage would put the module in its place
from .render.node import render

if TYPE_CHECKING:  # type checkers and editors see every name; at run time each loads on first use
    from .core.app import App, Quit, Resize, quit, run_inline
    from .core.drag import Drag, drag_ghost, dropped_paths, move_between, reorder
    from .core.effects import Toast, copy, focus, focus_back, pop, push, run, send, toast
    from .core.keys import Click, Copies, FocusIn, FocusOut, Key, MouseMove, Paste, Release, Scroll
    from .core.pilot import Pilot
    from .core.selection import area_text
    from .core.state import Field, Model, approach, clamp, insert_at, move, remove_at, set_at
    from .core.update import Update
    from .core.worker import cancel, work
    from .graphics.canvas import Canvas
    from .graphics.diagram import Diagram
    from .graphics.graph import Graph, GraphEdge, GraphNode
    from .graphics.graphview import GraphView
    from .graphics.image import Bitmap, Image, Pixels, decode_png, decode_ppm
    from .graphics.nodes import NodeBox, NodeEditor, NodeEditorState, Wire
    from .graphics.plot import Plot
    from .graphics.qrcode import QRCode
    from .graphics.sequence import Sequence, SequenceView
    from .layout.box import Box, Collapsible, CollapsibleState, Panel, Rule
    from .layout.dock import Dock
    from .layout.fit import Fit
    from .layout.grid import Grid, Span
    from .layout.menu import Menu, MenuItem, MenuState, menu
    from .layout.overlay import Layers, Modal
    from .layout.panes import SplitPane, SplitState, Tooltip
    from .layout.scope import Scope
    from .layout.stack import Align, Center, Spacer, Wrap
    from .layout.viewport import Viewport
    from .render.anim import Tween, blend, bounce, ease_in, ease_in_out, ease_out, frame_now, gradient, linear, pulse
    from .render.buffer import Buffer
    from .render.export import save_frame
    from .render.geometry import Rect
    from .render.markup import markup
    from .render.node import Col, Component, Node, Row, Stack, Text, Widget, each, lazy, render, render_to_string
    from .render.style import (
        Style,
        color_mode,
        default_border,
        default_solid,
        set_border,
        set_color_mode,
        set_solid,
    )
    from .render.syntax import Code
    from .render.theme import THEMES, SetTheme, Theme, current_theme, set_theme
    from .widgets.data.ast import ast_tree
    from .widgets.data.finder import Finder, FinderState, find, fuzzy_filter, fuzzy_match
    from .widgets.data.json import json_tree
    from .widgets.data.list import List, ListState
    from .widgets.data.log import Log, LogState
    from .widgets.data.markdown import Markdown
    from .widgets.data.table import Table, TableState
    from .widgets.data.tabs import Tabs
    from .widgets.data.tree import Tree, TreeNode, TreeState, file_roots
    from .widgets.dialogs.ask import alert, choose, confirm, prompt
    from .widgets.dialogs.color import pick_color
    from .widgets.dialogs.date import pick_date
    from .widgets.dialogs.file import pick_file
    from .widgets.dialogs.settings import Change, Setting, settings
    from .widgets.dialogs.theme import ThemePicker, pick_theme
    from .widgets.editor.modal import EditorCommand, ModalEditorState
    from .widgets.editor.view import ModalEditor
    from .widgets.effects.ambient import Fireworks, Rain, Snow
    from .widgets.effects.logo import Logo
    from .widgets.effects.reveal import Reveal
    from .widgets.feedback.bigtext import BigText, Shimmer
    from .widgets.feedback.charts import BarChart, BrailleCanvas, LineChart, Sparkline
    from .widgets.feedback.diff import Diff
    from .widgets.feedback.gauge import Gauge
    from .widgets.feedback.heatmap import Heatmap
    from .widgets.feedback.meter import FrameMeter
    from .widgets.feedback.paginator import Paginator
    from .widgets.feedback.progress import Progress
    from .widgets.feedback.spinner import Spinner
    from .widgets.feedback.stepper import Stepper
    from .widgets.feedback.timers import Timer, TimerState, format_duration
    from .widgets.feedback.toast import Toasts
    from .widgets.frame.breadcrumbs import Breadcrumbs
    from .widgets.frame.footer import Footer, Help
    from .widgets.frame.header import Clock, Header
    from .widgets.input.autocomplete import Autocomplete, Suggest
    from .widgets.input.button import Button, Clickable
    from .widgets.input.calendar import Calendar, DateState
    from .widgets.input.choice import RadioGroup
    from .widgets.input.field import Input, TextArea
    from .widgets.input.form import Form, FormField, FormItem, FormState
    from .widgets.input.keyvalue import KeyValueEditor, KeyValueRow, KeyValueState
    from .widgets.input.mask import unmask
    from .widgets.input.select import Select, SelectState
    from .widgets.input.slider import Slider, slide
    from .widgets.input.tags import Tags, TagsState
    from .widgets.input.toggle import Checkbox, Switch
    from .widgets.terminal import Terminal, TerminalState

# name -> module that defines it. `import tuitela` loads nothing heavy; `from tuitela import App` loads only
# what App needs. Graphics, the terminal widget, editors and the demo load only when an app uses them.
_SOURCES = {
    "run": "core.effects",
    "FrameMeter": "widgets.feedback.meter",
    "lazy": "render.node",
    "each": "render.node",
    "Scope": "layout.scope",
    "CollapsibleState": "layout.box",
    "file_roots": "widgets.data.tree",
    "TreeState": "widgets.data.tree",
    "TableState": "widgets.data.table",
    "LogState": "widgets.data.log",
    "Log": "widgets.data.log",
    "unmask": "widgets.input.mask",
    "TimerState": "widgets.feedback.timers",
    "Timer": "widgets.feedback.timers",
    "List": "widgets.data.list",
    "ListState": "widgets.data.list",
    "Widget": "render.node",
    "focus": "core.effects",
    "focus_back": "core.effects",
    "push": "core.effects",
    "pop": "core.effects",
    "Change": "widgets.dialogs.settings",
    "frame_now": "render.anim",
    "App": "core.app",
    "Quit": "core.app",
    "quit": "core.app",
    "Resize": "core.app",
    "run_inline": "core.app",
    "Drag": "core.drag",
    "drag_ghost": "core.drag",
    "dropped_paths": "core.drag",
    "move_between": "core.drag",
    "reorder": "core.drag",
    "alert": "widgets.dialogs.ask",
    "choose": "widgets.dialogs.ask",
    "confirm": "widgets.dialogs.ask",
    "copy": "core.effects",
    "pick_theme": "widgets.dialogs.theme",
    "prompt": "widgets.dialogs.ask",
    "send": "core.effects",
    "toast": "core.effects",
    "Click": "core.keys",
    "Copies": "core.keys",
    "FocusIn": "core.keys",
    "FocusOut": "core.keys",
    "Key": "core.keys",
    "MouseMove": "core.keys",
    "Paste": "core.keys",
    "Release": "core.keys",
    "Scroll": "core.keys",
    "Pilot": "core.pilot",
    "area_text": "core.selection",
    "approach": "core.state",
    "clamp": "core.state",
    "Field": "core.state",
    "insert_at": "core.state",
    "Model": "core.state",
    "move": "core.state",
    "remove_at": "core.state",
    "set_at": "core.state",
    "Update": "core.update",
    "cancel": "core.worker",
    "work": "core.worker",
    "Canvas": "graphics.canvas",
    "Diagram": "graphics.diagram",
    "Graph": "graphics.graph",
    "GraphEdge": "graphics.graph",
    "GraphNode": "graphics.graph",
    "GraphView": "graphics.graphview",
    "Bitmap": "graphics.image",
    "decode_png": "graphics.image",
    "decode_ppm": "graphics.image",
    "Image": "graphics.image",
    "Pixels": "graphics.image",
    "NodeBox": "graphics.nodes",
    "NodeEditor": "graphics.nodes",
    "NodeEditorState": "graphics.nodes",
    "Wire": "graphics.nodes",
    "Plot": "graphics.plot",
    "QRCode": "graphics.qrcode",
    "Sequence": "graphics.sequence",
    "SequenceView": "graphics.sequence",
    "Box": "layout.box",
    "Collapsible": "layout.box",
    "Panel": "layout.box",
    "Rule": "layout.box",
    "Menu": "layout.menu",
    "menu": "layout.menu",
    "MenuItem": "layout.menu",
    "MenuState": "layout.menu",
    "Layers": "layout.overlay",
    "Modal": "layout.overlay",
    "SplitPane": "layout.panes",
    "SplitState": "layout.panes",
    "Tooltip": "layout.panes",
    "Align": "layout.stack",
    "Center": "layout.stack",
    "Col": "render.node",
    "Dock": "layout.dock",
    "Fit": "layout.fit",
    "Grid": "layout.grid",
    "Span": "layout.grid",
    "Row": "render.node",
    "Spacer": "layout.stack",
    "Stack": "render.node",
    "Wrap": "layout.stack",
    "Viewport": "layout.viewport",
    "blend": "render.anim",
    "bounce": "render.anim",
    "ease_in": "render.anim",
    "ease_in_out": "render.anim",
    "ease_out": "render.anim",
    "gradient": "render.anim",
    "linear": "render.anim",
    "pulse": "render.anim",
    "Tween": "render.anim",
    "Buffer": "render.buffer",
    "save_frame": "render.export",
    "Rect": "render.geometry",
    "markup": "render.markup",
    "Component": "render.node",
    "Node": "render.node",
    "render": "render.node",
    "render_to_string": "render.node",
    "Text": "render.node",
    "color_mode": "render.style",
    "default_border": "render.style",
    "default_solid": "render.style",
    "set_solid": "render.style",
    "set_border": "render.style",
    "set_color_mode": "render.style",
    "Style": "render.style",
    "Code": "render.syntax",
    "current_theme": "render.theme",
    "set_theme": "render.theme",
    "SetTheme": "render.theme",
    "Theme": "render.theme",
    "THEMES": "render.theme",
    "ast_tree": "widgets.data.ast",
    "BarChart": "widgets.feedback.charts",
    "Progress": "widgets.feedback.progress",
    "Sparkline": "widgets.feedback.charts",
    "Spinner": "widgets.feedback.spinner",
    "KeyValueEditor": "widgets.input.keyvalue",
    "KeyValueRow": "widgets.input.keyvalue",
    "KeyValueState": "widgets.input.keyvalue",
    "RadioGroup": "widgets.input.choice",
    "Stepper": "widgets.feedback.stepper",
    "Breadcrumbs": "widgets.frame.breadcrumbs",
    "slide": "widgets.input.slider",
    "Slider": "widgets.input.slider",
    "Tags": "widgets.input.tags",
    "TagsState": "widgets.input.tags",
    "pick_color": "widgets.dialogs.color",
    "pick_date": "widgets.dialogs.date",
    "pick_file": "widgets.dialogs.file",
    "find": "widgets.data.finder",
    "Finder": "widgets.data.finder",
    "FinderState": "widgets.data.finder",
    "fuzzy_match": "widgets.data.finder",
    "fuzzy_filter": "widgets.data.finder",
    "Form": "widgets.input.form",
    "FormItem": "widgets.input.form",
    "FormState": "widgets.input.form",
    "Button": "widgets.input.button",
    "Clickable": "widgets.input.button",
    "Checkbox": "widgets.input.toggle",
    "FormField": "widgets.input.form",
    "Input": "widgets.input.field",
    "Switch": "widgets.input.toggle",
    "TextArea": "widgets.input.field",
    "Fireworks": "widgets.effects.ambient",
    "Rain": "widgets.effects.ambient",
    "Reveal": "widgets.effects.reveal",
    "Snow": "widgets.effects.ambient",
    "Clock": "widgets.frame.header",
    "Footer": "widgets.frame.footer",
    "Header": "widgets.frame.header",
    "Help": "widgets.frame.footer",
    "Select": "widgets.input.select",
    "SelectState": "widgets.input.select",
    "Table": "widgets.data.table",
    "Tabs": "widgets.data.tabs",
    "Toast": "core.effects",
    "Toasts": "widgets.feedback.toast",
    "Tree": "widgets.data.tree",
    "TreeNode": "widgets.data.tree",
    "Logo": "widgets.effects.logo",
    "Markdown": "widgets.data.markdown",
    "EditorCommand": "widgets.editor.modal",
    "ModalEditor": "widgets.editor.view",
    "ModalEditorState": "widgets.editor.modal",
    "ThemePicker": "widgets.dialogs.theme",
    "Setting": "widgets.dialogs.settings",
    "settings": "widgets.dialogs.settings",
    "Autocomplete": "widgets.input.autocomplete",
    "Suggest": "widgets.input.autocomplete",
    "Terminal": "widgets.terminal",
    "TerminalState": "widgets.terminal",
    "format_duration": "widgets.feedback.timers",
    "Gauge": "widgets.feedback.gauge",
    "Heatmap": "widgets.feedback.heatmap",
    "BigText": "widgets.feedback.bigtext",
    "BrailleCanvas": "widgets.feedback.charts",
    "Calendar": "widgets.input.calendar",
    "DateState": "widgets.input.calendar",
    "Diff": "widgets.feedback.diff",
    "json_tree": "widgets.data.json",
    "LineChart": "widgets.feedback.charts",
    "Paginator": "widgets.feedback.paginator",
    "Shimmer": "widgets.feedback.bigtext",
}

__all__ = [
    "THEMES",
    "Align",
    "App",
    "Autocomplete",
    "BarChart",
    "BigText",
    "Bitmap",
    "Box",
    "BrailleCanvas",
    "Breadcrumbs",
    "Buffer",
    "Button",
    "Calendar",
    "Canvas",
    "Center",
    "Change",
    "Checkbox",
    "Click",
    "Clickable",
    "Clock",
    "Code",
    "Col",
    "Collapsible",
    "CollapsibleState",
    "Component",
    "Copies",
    "DateState",
    "Diagram",
    "Diff",
    "Dock",
    "Drag",
    "EditorCommand",
    "Field",
    "Finder",
    "FinderState",
    "Fireworks",
    "Fit",
    "FocusIn",
    "FocusOut",
    "Footer",
    "Form",
    "FormField",
    "FormItem",
    "FormState",
    "FrameMeter",
    "Gauge",
    "Graph",
    "GraphEdge",
    "GraphNode",
    "GraphView",
    "Grid",
    "Header",
    "Heatmap",
    "Help",
    "Image",
    "Input",
    "Key",
    "KeyValueEditor",
    "KeyValueRow",
    "KeyValueState",
    "Layers",
    "LineChart",
    "List",
    "ListState",
    "Log",
    "LogState",
    "Logo",
    "Markdown",
    "Menu",
    "MenuItem",
    "MenuState",
    "Modal",
    "ModalEditor",
    "ModalEditorState",
    "Model",
    "MouseMove",
    "Node",
    "NodeBox",
    "NodeEditor",
    "NodeEditorState",
    "Paginator",
    "Panel",
    "Paste",
    "Pilot",
    "Pixels",
    "Plot",
    "Progress",
    "QRCode",
    "Quit",
    "RadioGroup",
    "Rain",
    "Rect",
    "Release",
    "Resize",
    "Reveal",
    "Row",
    "Rule",
    "Scope",
    "Scroll",
    "Select",
    "SelectState",
    "Sequence",
    "SequenceView",
    "SetTheme",
    "Setting",
    "Shimmer",
    "Slider",
    "Snow",
    "Spacer",
    "Span",
    "Sparkline",
    "Spinner",
    "SplitPane",
    "SplitState",
    "Stack",
    "Stepper",
    "Style",
    "Suggest",
    "Switch",
    "Table",
    "TableState",
    "Tabs",
    "Tags",
    "TagsState",
    "Terminal",
    "TerminalState",
    "Text",
    "TextArea",
    "Theme",
    "ThemePicker",
    "Timer",
    "TimerState",
    "Toast",
    "Toasts",
    "Tooltip",
    "Tree",
    "TreeNode",
    "TreeState",
    "Tween",
    "Update",
    "Viewport",
    "Widget",
    "Wire",
    "Wrap",
    "alert",
    "approach",
    "area_text",
    "ast_tree",
    "blend",
    "bounce",
    "cancel",
    "choose",
    "clamp",
    "color_mode",
    "confirm",
    "copy",
    "current_theme",
    "decode_png",
    "decode_ppm",
    "default_border",
    "default_solid",
    "drag_ghost",
    "dropped_paths",
    "each",
    "ease_in",
    "ease_in_out",
    "ease_out",
    "file_roots",
    "find",
    "focus",
    "focus_back",
    "format_duration",
    "frame_now",
    "fuzzy_filter",
    "fuzzy_match",
    "gradient",
    "insert_at",
    "json_tree",
    "lazy",
    "linear",
    "markup",
    "menu",
    "move",
    "move_between",
    "pick_color",
    "pick_date",
    "pick_file",
    "pick_theme",
    "pop",
    "prompt",
    "pulse",
    "push",
    "quit",
    "remove_at",
    "render",
    "render_to_string",
    "reorder",
    "run",
    "run_inline",
    "save_frame",
    "send",
    "set_at",
    "set_border",
    "set_color_mode",
    "set_solid",
    "set_theme",
    "settings",
    "slide",
    "toast",
    "unmask",
    "work",
]


def __getattr__(name: str) -> Any:
    module = _SOURCES.get(name)
    if module is None:
        raise AttributeError(f"module 'tuitela' has no attribute {name!r}")
    value = getattr(importlib.import_module(f"tuitela.{module}"), name)
    globals()[name] = value  # next time it is a plain attribute
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
