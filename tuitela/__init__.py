"""tuitela: a Python TUI with the Elm architecture, themes, components and diff-based rendering."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .loader import loader

# `render` is both a function and the name of a subpackage: bind the function now, or the first import of
# the subpackage would put the module in its place
from .render.node import render

if TYPE_CHECKING:  # type checkers and editors see every name; at run time each loads on first use
    from . import fx, widget
    from .core.app import App, Quit, Resize, run_inline
    from .core.drag import Drag, drag_ghost, dropped_paths, move_between
    from .core.effects import Toast
    from .core.keys import Click, FocusIn, FocusOut, Key, MouseMove, Paste, Release, Scroll
    from .core.pilot import Pilot, Tour
    from .core.routing import AppKeys
    from .core.state import Field, Model, approach, clamp, insert_at, move, remove_at, set_at
    from .core.update import Update
    from .graphics.canvas import Canvas
    from .graphics.diagram import Diagram
    from .graphics.graph import Graph, GraphEdge, GraphNode
    from .graphics.graphview import GraphView
    from .graphics.image import Bitmap, Image, Pixels
    from .graphics.nodes import NodeBox, NodeEditor, NodeEditorState, Wire
    from .graphics.plot import Plot
    from .graphics.qrcode import QRCode
    from .graphics.sequence.model import Sequence
    from .graphics.sequence.view import SequenceView
    from .layout.box import Box, Collapsible, CollapsibleState, Panel, Rule
    from .layout.dock import Dock
    from .layout.fit import Fit
    from .layout.grid import Grid, Span
    from .layout.menu import Menu, MenuItem, MenuState
    from .layout.overlay import Layers, Modal
    from .layout.panes import SplitPane, SplitPaneState, Tooltip
    from .layout.scope import Scope
    from .layout.stack import Align, Center, Spacer, Wrap
    from .layout.viewport import Viewport
    from .render.anim import Spring, Tween, blend, gradient, pulse
    from .render.cast import cast_to_svg, export_gif
    from .render.export import save_frame
    from .render.look import SetLook, look
    from .render.markup import markup
    from .render.node import Col, Row, Stack, Text, each, lazy, render, render_to_string
    from .render.style import Style
    from .render.syntax import Code
    from .render.theme import THEMES, Theme
    from .widgets.data.ast import ast_tree
    from .widgets.data.bullets import Bullets
    from .widgets.data.finder import Finder, FinderState, fuzzy_filter, fuzzy_match
    from .widgets.data.json import json_tree
    from .widgets.data.list import List, ListState
    from .widgets.data.log import Log, Logged, LogHandler, LogState
    from .widgets.data.markdown import Markdown
    from .widgets.data.pretty import Pretty, Traceback
    from .widgets.data.table import Table, TableState
    from .widgets.data.tabs import Tabs
    from .widgets.data.tree import Tree, TreeNode, TreeState, file_roots
    from .widgets.dialogs.settings import Change, Setting
    from .widgets.dialogs.theme import ThemePicker
    from .widgets.editor.modal import EditorCommand, ModalEditorState
    from .widgets.editor.view import ModalEditor
    from .widgets.effects.ambient import Fireworks, Rain, Snow
    from .widgets.effects.logo import Logo
    from .widgets.effects.reveal import Reveal
    from .widgets.feedback.bigtext import BigText, Shimmer
    from .widgets.feedback.charts import BarChart, LineChart, Sparkline
    from .widgets.feedback.diff import Diff
    from .widgets.feedback.gauge import Gauge
    from .widgets.feedback.heatmap import Heatmap
    from .widgets.feedback.meter import FrameMeter
    from .widgets.feedback.paginator import Paginator
    from .widgets.feedback.progress import Progress, Task
    from .widgets.feedback.spinner import Spinner
    from .widgets.feedback.stepper import Stepper
    from .widgets.feedback.timers import Timer, TimerState, format_duration
    from .widgets.feedback.toast import Toasts
    from .widgets.frame.breadcrumbs import Breadcrumbs
    from .widgets.frame.footer import Footer, Help
    from .widgets.frame.header import Clock, Header
    from .widgets.input.autocomplete import Autocomplete, AutocompleteState
    from .widgets.input.button import Button, Clickable
    from .widgets.input.calendar import Calendar, CalendarState
    from .widgets.input.choice import RadioGroup
    from .widgets.input.field import Input, TextArea
    from .widgets.input.form import Form, FormField, FormItem, FormState
    from .widgets.input.keyvalue import KeyValueEditor, KeyValueRow, KeyValueState
    from .widgets.input.mask import unmask
    from .widgets.input.select import Select, SelectState
    from .widgets.input.slider import Slider
    from .widgets.input.tags import Tags, TagsState
    from .widgets.input.toggle import Checkbox, Switch
    from .widgets.terminal import Terminal, TerminalState

# name -> module that defines it. `import tuitela` loads nothing heavy; `from tuitela import App` loads only
# what App needs. Graphics, the terminal widget, editors and the demo load only when an app uses them.
_SOURCES = {
    "Spring": "render.anim",
    "LogHandler": "widgets.data.log",
    "Logged": "widgets.data.log",
    "ListGroup": "widgets.common",
    "Bullets": "widgets.data.bullets",
    "Pretty": "widgets.data.pretty",
    "Traceback": "widgets.data.pretty",
    "Task": "widgets.feedback.progress",
    "fx": "fx",  # a module: `fx.toast(...)`
    "widget": "widget",  # a module: `from tuitela.widget import Node`
    "look": "render.look",
    "SetLook": "render.look",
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
    "Change": "widgets.dialogs.settings",
    "App": "core.app",
    "AppKeys": "core.routing",
    "Quit": "core.app",
    "Resize": "core.app",
    "run_inline": "core.app",
    "Drag": "core.drag",
    "drag_ghost": "core.drag",
    "dropped_paths": "core.drag",
    "move_between": "core.drag",
    "Click": "core.keys",
    "FocusIn": "core.keys",
    "FocusOut": "core.keys",
    "Key": "core.keys",
    "MouseMove": "core.keys",
    "Paste": "core.keys",
    "Release": "core.keys",
    "Scroll": "core.keys",
    "Pilot": "core.pilot",
    "Tour": "core.pilot",
    "approach": "core.state",
    "clamp": "core.state",
    "Field": "core.state",
    "insert_at": "core.state",
    "Model": "core.state",
    "move": "core.state",
    "remove_at": "core.state",
    "set_at": "core.state",
    "Update": "core.update",
    "Canvas": "graphics.canvas",
    "Diagram": "graphics.diagram",
    "Graph": "graphics.graph",
    "GraphEdge": "graphics.graph",
    "GraphNode": "graphics.graph",
    "GraphView": "graphics.graphview",
    "Bitmap": "graphics.image",
    "Image": "graphics.image",
    "Pixels": "graphics.image",
    "NodeBox": "graphics.nodes",
    "NodeEditor": "graphics.nodes",
    "NodeEditorState": "graphics.nodes",
    "Wire": "graphics.nodes",
    "Plot": "graphics.plot",
    "QRCode": "graphics.qrcode",
    "Sequence": "graphics.sequence.model",
    "SequenceView": "graphics.sequence.view",
    "Box": "layout.box",
    "Collapsible": "layout.box",
    "Panel": "layout.box",
    "Rule": "layout.box",
    "Menu": "layout.menu",
    "MenuItem": "layout.menu",
    "MenuState": "layout.menu",
    "Layers": "layout.overlay",
    "Modal": "layout.overlay",
    "SplitPane": "layout.panes",
    "SplitPaneState": "layout.panes",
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
    "gradient": "render.anim",
    "pulse": "render.anim",
    "Tween": "render.anim",
    "cast_to_svg": "render.cast",
    "export_gif": "render.cast",
    "save_frame": "render.export",
    "markup": "render.markup",
    "render": "render.node",
    "render_to_string": "render.node",
    "Text": "render.node",
    "Style": "render.style",
    "Code": "render.syntax",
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
    "Slider": "widgets.input.slider",
    "Tags": "widgets.input.tags",
    "TagsState": "widgets.input.tags",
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
    "Autocomplete": "widgets.input.autocomplete",
    "AutocompleteState": "widgets.input.autocomplete",
    "Terminal": "widgets.terminal",
    "TerminalState": "widgets.terminal",
    "format_duration": "widgets.feedback.timers",
    "Gauge": "widgets.feedback.gauge",
    "Heatmap": "widgets.feedback.heatmap",
    "BigText": "widgets.feedback.bigtext",
    "Calendar": "widgets.input.calendar",
    "CalendarState": "widgets.input.calendar",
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
    "AppKeys",
    "Autocomplete",
    "AutocompleteState",
    "BarChart",
    "BigText",
    "Bitmap",
    "Box",
    "Breadcrumbs",
    "Bullets",
    "Button",
    "Calendar",
    "CalendarState",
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
    "ListGroup",
    "ListState",
    "Log",
    "LogHandler",
    "LogState",
    "Logged",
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
    "NodeBox",
    "NodeEditor",
    "NodeEditorState",
    "Paginator",
    "Panel",
    "Paste",
    "Pilot",
    "Pixels",
    "Plot",
    "Pretty",
    "Progress",
    "QRCode",
    "Quit",
    "RadioGroup",
    "Rain",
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
    "SetLook",
    "Setting",
    "Shimmer",
    "Slider",
    "Snow",
    "Spacer",
    "Span",
    "Sparkline",
    "Spinner",
    "SplitPane",
    "SplitPaneState",
    "Spring",
    "Stack",
    "Stepper",
    "Style",
    "Switch",
    "Table",
    "TableState",
    "Tabs",
    "Tags",
    "TagsState",
    "Task",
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
    "Tour",
    "Traceback",
    "Tree",
    "TreeNode",
    "TreeState",
    "Tween",
    "Update",
    "Viewport",
    "Wire",
    "Wrap",
    "approach",
    "ast_tree",
    "blend",
    "cast_to_svg",
    "clamp",
    "drag_ghost",
    "dropped_paths",
    "each",
    "export_gif",
    "file_roots",
    "format_duration",
    "fuzzy_filter",
    "fuzzy_match",
    "fx",
    "gradient",
    "insert_at",
    "json_tree",
    "lazy",
    "look",
    "markup",
    "move",
    "move_between",
    "pulse",
    "remove_at",
    "render",
    "render_to_string",
    "run_inline",
    "save_frame",
    "set_at",
    "unmask",
    "widget",
]


__getattr__ = loader(__name__, _SOURCES)  # `fx` and `widget` map to themselves: modules of their own


def __dir__() -> list[str]:
    return sorted(__all__)
