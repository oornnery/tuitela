"""Files: a lazy Tree of the real folder (`file_roots`) and a preview with Code, Markdown or Image. An SVG is a
picture (a tuitela capture comes back as its own cells); `s` shows its source instead."""

from __future__ import annotations

import struct
from pathlib import Path

from .... import Code, Image, Markdown, Model, Panel, Row, Text, Tree, TreeNode, TreeState, Update, Viewport, file_roots
from ....graphics.image import load_screen
from ....graphics.svg.read import is_svg
from ...page import Page

ROOT = Path.cwd()
MAX_PREVIEW = 30_000
LANGUAGES = {".py": "python", ".js": "javascript", ".ts": "javascript", ".rs": "rust", ".go": "go",
             ".sh": "bash", ".json": "json", ".toml": "toml"}
PNG_HEAD, GIF_HEAD = b"\x89PNG\r\n\x1a\n", b"GIF8"
PNG_SIZE, GIF_SIZE = slice(16, 24), slice(6, 10)  # width and height in the PNG's IHDR and the GIF's screen
PPM_SUFFIXES = (".ppm", ".pnm")
PPM_BYTES_PER_PIXEL = 3  # P6; the text form (P3) is larger, so its pixel count is overestimated
PREVIEW_PIXELS = 1024 * 512  # larger images are not decoded here: pure Python takes up to half a second for this
SVG_SUFFIX = ".svg"


class State(Model):
    tree: TreeState = TreeState(file_roots(ROOT))  # each folder lists its entries the first time it opens
    opened: str = ""
    source: bool = False  # an SVG's text instead of its picture (s)


update = Update()


@update.key("s", help="svg: picture / source")
def toggle_source(s: State) -> State:
    return s.set(source=not s.source)


def picked(s: State, node: TreeNode) -> State:
    return s.set(opened=str(node.data.relative_to(ROOT)))


def is_image(path: Path, head: bytes) -> bool:
    return head.startswith((PNG_HEAD, GIF_HEAD)) or path.suffix.lower() in PPM_SUFFIXES


def image_pixels(head: bytes, size: int) -> int:
    """Pixels the image declares, read from its header without decoding it."""
    if head.startswith(PNG_HEAD) and len(head) >= PNG_SIZE.stop:
        width, height = struct.unpack(">II", head[PNG_SIZE])
    elif head.startswith(GIF_HEAD) and len(head) >= GIF_SIZE.stop:
        width, height = struct.unpack("<HH", head[GIF_SIZE])
    else:
        return size // PPM_BYTES_PER_PIXEL
    return width * height


def picture(path: Path, head: bytes, size: int):
    """The image in real pixels where the terminal draws them, in half blocks elsewhere; decoded once, cached."""
    pixels = image_pixels(head, size)
    if pixels > PREVIEW_PIXELS:
        return Text(f"image too large to preview here ({pixels} pixels)", style="$muted")
    return Image(str(path), protocol="auto")


def svg_preview(path: Path, data: bytes, source: bool):
    """An SVG: a tuitela capture as its cells (it scrolls), any other as a picture, or its text with `s`."""
    if source:
        return Code(data.decode("utf-8", errors="replace"), line_numbers=True)
    if load_screen(str(path)) is not None:
        return Viewport(Image(str(path)), sideways=True, focusable=True, key=str(path))
    return Image(str(path), protocol="auto")


def preview(path: Path | None, source: bool = False):
    if path is None:
        return Text("")
    try:
        if path.is_dir():
            return Text(f"folder with {sum(1 for _ in path.iterdir())} items", style="$muted")
        with path.open("rb") as f:
            data = f.read(MAX_PREVIEW)
        size = path.stat().st_size
    except OSError as e:
        return Text(f"could not read it: {e}", style="$error")
    if path.suffix.lower() == SVG_SUFFIX and is_svg(data):
        return svg_preview(path, data, source)
    if is_image(path, data):
        return picture(path, data, size)
    if b"\0" in data:
        return Text(f"binary file ({size} bytes)", style="$muted")
    text = data.decode("utf-8", errors="replace")
    return Markdown(text) if path.suffix == ".md" else Code(text, LANGUAGES.get(path.suffix), line_numbers=True)


def title(s: State, path: Path | None) -> str:
    if path is None:
        return "preview"
    parts = [path.name] + (["s: picture or source"] if path.suffix.lower() == SVG_SUFFIX else [])
    return " · ".join(parts + ([f"enter opened {s.opened}"] if s.opened else []))


def view(s: State):
    node = s.tree.current
    path = node.data if node is not None else None
    body, name = preview(path, s.source), title(s, path)
    with Row(gap=1, grow=1):
        with Panel(title=ROOT.name, width="35%"):
            yield Tree(s.tree, on_pick=picked)
        with Panel(title=name, grow=1):
            # an image fits the panel as it is: a scrolled picture could not carry real pixels
            yield body if isinstance(body, (Image, Viewport)) else Viewport(body, focusable=True, key=name)


PAGE = Page("Files", "Data", "Lazy Tree of the real folder and a preview with Code, Markdown or Image", view, '''
tree: TreeState = TreeState(file_roots(Path(".")))   # folders load when they open
Tree(m.tree, on_pick=open_file)       # → ← open and close, enter on a file picks it
m.tree.current.data                     # the marked Path
Viewport(Code(text, language="python", line_numbers=True))   # scrolls by itself
Image(str(path), protocol="auto")    # PNG, GIF, PPM, SVG: pixels or half blocks
''', State(), update)
