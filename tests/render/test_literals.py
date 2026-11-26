"""The `Literal` types of the string options: the values a type checker accepts are the values the code accepts."""

from typing import get_args

import pytest

from tuitela import Align, Button, Canvas, Image, Paginator, Row, Text, Viewport, fx
from tuitela.graphics import canvas, graph, image, qrcode
from tuitela.layout import box
from tuitela.render import anim, node, options, style, syntax
from tuitela.widgets.data import bullets, cells, log, table, tabs, tree
from tuitela.widgets.feedback import progress, spinner, toast
from tuitela.widgets.input import field, form


@pytest.mark.parametrize(("literal", "values"), [
    (options.Cross, node.CROSS),
    (options.Justify, node.JUSTIFY),
    (options.Side, node.ALIGNS),
    (options.Side, box.SIDES),
    (options.Side, tuple(sorted(table.ALIGNS))),
    (options.ColorMode, style.COLOR_MODES),
    (options.CanvasMode, canvas.MODES),
    (options.ImageProtocol, image.PROTOCOLS),
    (options.QRLevel, qrcode.LEVELS),
    (options.NodeShape, graph.SHAPES),
    (options.EdgeKind, graph.EDGE_KINDS),
    (options.Direction, graph.DIRECTIONS),
    (options.FieldKind, form.KINDS),
    (options.LogLevel, tuple(log.LEVELS)),
    (options.Ease, tuple(anim.EASES)),
    (options.TableCursor, table.CURSORS),
    (options.TableGrid, tuple(cells.LINES)),
    (options.TreeGuides, tuple(tree.GUIDES)),
    (options.ProgressLook, tuple(progress.LOOKS)),
    (options.ProgressColumn, progress.COLUMNS),
    (options.SpinnerKind, tuple(spinner.SPINNERS)),
    (options.CodeMark, tuple(syntax.MARKS)),
    (options.BulletMarker, bullets.MARKERS),
    (options.TabsLook, tabs.LOOKS),
    (options.ToastPlace, tuple(toast.PLACES)),
    (options.InputLook, field.LOOKS),
    (options.ToastKind, tuple(box.KIND_COLORS)),
    (options.Variant, node.BADGE_VARIANTS),
])
def test_a_literal_lists_exactly_what_the_code_accepts(literal, values):
    assert set(get_args(literal)) == set(values)


def test_the_border_literal_names_every_border():
    assert set(get_args(options.Border)) == set(style.BORDERS)


def test_the_values_of_each_literal_are_accepted_at_run_time():
    for variant in get_args(options.Variant):
        Button("x", variant=variant)
    for kind in get_args(options.ToastKind):
        assert fx.toast("x", kind).kind == kind
    for kind in get_args(options.PaginatorKind):
        Paginator(0, 3, kind=kind)
    for side in get_args(options.Horizontal):
        for edge in get_args(options.Vertical):
            Align(Text("x"), side, edge)
    for anchor in get_args(options.Anchor):
        Viewport(Text("x"), anchor=anchor)
    for mode in get_args(options.CanvasMode):
        Canvas(2, 2, mode=mode)
    for protocol in get_args(options.ImageProtocol):
        Image(b"", protocol=protocol)
    for justify in get_args(options.Justify):
        Row(Text("x"), justify=justify)
