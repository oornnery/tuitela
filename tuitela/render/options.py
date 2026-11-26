"""The values of the options given as text (`variant="primary"`, `justify="between"`...), as `Literal` types: an
editor completes them and a type checker points out a value that does not exist. The tuples the code checks at
run time come from these types (`get_args`), so the two never disagree."""

from __future__ import annotations

from typing import Literal

Variant = Literal["default", "primary", "success", "warning", "error"]  # Button
Side = Literal["left", "center", "right"]  # Text, the title of a Box, Rule, the columns of a Table
Horizontal = Literal["left", "center", "middle", "right"]  # Align: "center" and "middle" are the same
Vertical = Literal["top", "center", "middle", "bottom"]
Cross = Literal["stretch", "start", "center", "end"]  # Row and Col: the other axis
Justify = Literal["start", "center", "end", "between", "around", "evenly"]  # Row and Col: the room left over
Border = Literal["rounded", "square", "double", "heavy", "ascii", "dashed", "dotted"]
ColorMode = Literal["truecolor", "256", "16", "none"]
Anchor = Literal["top", "bottom"]  # Viewport
ToastKind = Literal["info", "success", "warning", "error"]
ToastPlace = Literal["bottom-right", "top-right", "top-left", "bottom-left", "top", "bottom"]  # App(toasts=)
LogLevel = Literal["debug", "info", "success", "warning", "error"]
PaginatorKind = Literal["dots", "numbers"]
FieldKind = Literal["text", "textarea", "check", "switch", "choice", "number", "multi"]  # FormItem
CanvasMode = Literal["braille", "block", "char"]
ImageProtocol = Literal["auto", "blocks", "kitty", "sixel", "iterm2"]
QRLevel = Literal["L", "M", "Q", "H"]
NodeShape = Literal["box", "round", "diamond", "circle"]  # GraphNode
EdgeKind = Literal["arrow", "line", "dotted", "thick"]  # GraphEdge
Direction = Literal["down", "right", "up", "left"]  # Graph
Ease = Literal["linear", "in", "out", "in_out", "bounce"]  # Tween
TableCursor = Literal["row", "cell", "column"]  # Table: what the arrows move and `on_pick` reports
TableGrid = Literal["none", "header", "lines", "full", "rounded"]  # Table: the lines between the cells
TreeGuides = Literal["normal", "bold", "double", "ascii", "none"]  # Tree: the lines that join a node to its parent
ProgressLook = Literal["bar", "line", "segments"]  # Progress
ProgressColumn = Literal["name", "bar", "count", "percent", "rate", "eta", "elapsed"]  # Progress of tasks
SpinnerKind = Literal["dots", "line", "arc", "circle", "bounce", "grow", "pulse", "clock"]
CodeMark = Literal["error", "warning", "added", "removed"]  # the marks in the gutter of Code
BulletMarker = Literal["•", "1.", "a.", "i."]  # Bullets
TabsLook = Literal["line", "box", "pill"]  # Tabs
InputLook = Literal["plain", "box", "underline", "filled"]  # Input
