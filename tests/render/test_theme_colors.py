"""Theme tokens resolve without an App, and no cache keeps the colours of the previous theme or colour mode."""

import subprocess
import sys

from tuitela import look
from tuitela.core.draw import _lit
from tuitela.graphics.nodes import SELECTED_STYLE, NodeBox, Wire, wire_cells
from tuitela.render.style import DEFAULT_PALETTE, Style, cell_style
from tuitela.render.theme import THEMES

PLAIN = (None, None, 0, None)


def test_tokens_resolve_before_any_theme_is_imported():
    code = ("import sys; from tuitela.render.style import Style; "
            "assert 'tuitela.render.theme' not in sys.modules; print(Style(fg='$primary', bg='$surface').cell)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == str(Style(fg="$primary", bg="$surface").cell) != str(PLAIN)


def test_the_default_palette_is_the_default_theme():
    assert THEMES["tokyo-night"].palette() == DEFAULT_PALETTE


def test_hover_highlight_follows_the_theme():
    before = look.theme
    try:
        look.set(theme="tokyo-night")
        _lit(PLAIN)
        look.set(theme="one-dark")
        assert _lit(PLAIN)[0] == cell_style("$primary", None, 0)[0]
        look.set(colors="256")
        assert _lit(PLAIN)[0] == cell_style("$primary", None, 0)[0]
    finally:
        look.set(colors="truecolor")
        look.set(theme=before)


def test_node_wires_follow_the_theme():
    boxes = (NodeBox("a", outputs=("o",)), NodeBox("b", at=(20, 0), inputs=("i",)))
    wire = Wire("a", "o", "b", "i")
    before = look.theme
    try:
        look.set(theme="tokyo-night")
        wire_cells(boxes, (wire,), wire)
        look.set(theme="one-dark")
        assert {style for *_, style in wire_cells(boxes, (wire,), wire)} == {SELECTED_STYLE.cell}
    finally:
        look.set(theme=before)
