"""The preview of the marked entry: images, Markdown, highlighted code, a hex dump for binaries, folder summaries.

PNG, GIF (its first frame) and PPM are drawn with the library's own decoders (in real pixels on terminals that
draw them: kitty, iTerm2, Windows Terminal, foot..., in half blocks elsewhere); JPEG, BMP and WebP show their size
only, since decoding them needs a dependency.
Only regular files are read (a named pipe would block, a device may never end), and only their first bytes.
`preview` reads the disk: the explorer runs it in a background job, never in `view()`.
"""

from __future__ import annotations

import os
import stat
import struct
from collections.abc import Callable
from pathlib import Path

from explorer.files import MAX_ENTRIES, human, inside, is_folder, visible
from tuitela import Bitmap, Code, Col, Image, Markdown, Text
from tuitela.widget import Node, decode_gif, decode_png, decode_ppm

MAX_PREVIEW = 40_000  # bytes of text shown
HEX_BYTES = 4096  # bytes shown in the hex dump
HEX_ROW = 16
PRINTABLE = range(0x20, 0x7F)
DRAWN = (".png", ".gif", ".ppm", ".pnm", ".svg")
VECTOR = ".svg"  # drawn by Image itself: a tuitela capture as its cells, any other as a picture
SNIFF = 32  # bytes read to tell a binary or an image header
PNG_HEAD = b"\x89PNG\r\n\x1a\n"
PNG_SIZE = slice(16, 24)  # width and height in the IHDR chunk
PPM_BYTES_PER_PIXEL = 3  # P6; the text form (P3) is larger, so its pixel count is overestimated
MAX_PIXELS = 2048 * 2048  # larger images are not decoded (pure Python: seconds of work)
MAX_IMAGE_BYTES = 16 * 1024 * 1024
PREVIEW_SIDE = 512  # the decoded image is shrunk to fit this many pixels a side before it reaches the view
NONBLOCK = getattr(os, "O_NONBLOCK", 0)  # opening a file swapped for a pipe must not wait for a writer
JPEG_SOF = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}  # start-of-frame markers (they carry the size)
JPEG_SCAN = 1 << 20  # bytes searched for the size


def message(text: str, style: str = "$muted") -> Text:
    return Text(text, style=style)


# ---------------------------------------------------------------- image sizes


def gif_size(head: bytes) -> tuple[int, int] | None:
    return struct.unpack("<HH", head[6:10]) if head[:4] == b"GIF8" and len(head) >= 10 else None


def bmp_size(head: bytes) -> tuple[int, int] | None:
    if head[:2] != b"BM" or len(head) < 26:
        return None
    w, h = struct.unpack("<ii", head[18:26])
    return w, abs(h)


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """Walk the JPEG segments up to the first start-of-frame, which holds the height and width."""
    if data[:2] != b"\xff\xd8":
        return None
    at = 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        marker, length = data[at + 1], struct.unpack(">H", data[at + 2 : at + 4])[0]
        if marker in JPEG_SOF:
            h, w = struct.unpack(">HH", data[at + 5 : at + 9])
            return w, h
        at += 2 + length
    return None


def image_kind(path: Path, data: bytes) -> tuple[str, tuple[int, int] | None] | None:
    """(format, size) of an image Image cannot draw; None when it is not one of them."""
    if data[:2] == b"\xff\xd8":
        return "JPEG", jpeg_size(data)
    if data[:2] == b"BM" and path.suffix.lower() == ".bmp":
        return "BMP", bmp_size(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WebP", None
    return None


def image_note(kind: str, size: tuple[int, int] | None) -> Node:
    dims = f" · {size[0]} × {size[1]} pixels" if size else ""
    return Col(Text((f"{kind} image", "bold"), (dims, "")),
               message("Only PNG, GIF, PPM and SVG are drawn (no extra dependency): this shows the size only."))


# ---------------------------------------------------------------- hex


def hex_row(offset: int, chunk: bytes) -> Text:
    hexes = " ".join(f"{b:02x}" for b in chunk).ljust(HEX_ROW * 3 - 1)
    text = "".join(chr(b) if b in PRINTABLE else "." for b in chunk)
    return Text((f"{offset:08x}  ", "$muted"), (hexes, ""), ("  │", "$border"), (text, "$secondary"),
                ("│", "$border"), wrap=False)


def hex_dump(data: bytes, size: int) -> Node:
    shown = data[:HEX_BYTES]
    rows = [hex_row(i, shown[i : i + HEX_ROW]) for i in range(0, len(shown), HEX_ROW)]
    more = [message(f"… first {human(len(shown))} of {human(size)}")] if size > len(shown) else []
    return Col(*rows, *more)


# ---------------------------------------------------------------- preview


def counted(n: int, what: str) -> str:
    return f"{n:,} {what}" if n == 1 else f"{n:,} {what}s"


def folder_summary(path: Path, hidden: bool) -> Node:
    try:
        entries = [e for e in path.iterdir() if visible(e.name, hidden)]
    except OSError as e:
        return message(f"could not read it: {e.strerror or e}", "$error")
    if not entries:
        return message("empty folder")
    folders = sum(is_folder(e) for e in entries)
    note = f" · the tree lists the first {MAX_ENTRIES}" if len(entries) > MAX_ENTRIES else ""
    return message(f"folder with {counted(folders, 'folder')} and {counted(len(entries) - folders, 'file')}{note}")


def link_note(root: Path, path: Path) -> Node | None:
    """A link that leads out of the root is not followed: show where it points instead."""
    if path.is_symlink() and not inside(root, path):
        return message("link to a place outside the opened folder: not followed", "$warning")
    if path.is_symlink() and path.is_dir():
        return message("link to a folder: not opened (it may loop)")
    return None


def read_head(path: Path, limit: int) -> tuple[bytes, int] | None:
    """Up to `limit` bytes of a regular file and its size; None for a pipe, socket or device (not opened)."""
    if not stat.S_ISREG(path.stat().st_mode):
        return None
    with os.fdopen(os.open(path, os.O_RDONLY | NONBLOCK), "rb") as f:
        return f.read(limit), os.fstat(f.fileno()).st_size


def pixels(data: bytes, size: int) -> int:
    if data.startswith(PNG_HEAD) and len(data) >= PNG_SIZE.stop:
        width, height = struct.unpack(">II", data[PNG_SIZE])
        return width * height
    gif = gif_size(data)
    return gif[0] * gif[1] if gif is not None else size // PPM_BYTES_PER_PIXEL


def decoder(data: bytes) -> Callable[[bytes], Bitmap]:
    if data.startswith(PNG_HEAD):
        return decode_png
    return decode_gif if gif_size(data) is not None else decode_ppm


def picture(data: bytes, size: int) -> Node:
    """Decode a PNG, GIF or PPM, refusing large ones, and shrink it: the view then only draws a small bitmap."""
    if pixels(data, size) > MAX_PIXELS or size > MAX_IMAGE_BYTES:
        return message(f"image too large to preview here ({human(size)})")
    try:
        bitmap = decoder(data)(data)
    except ValueError as e:
        return message(f"image: {e}", "$error")
    scale = min(1.0, PREVIEW_SIDE / bitmap.width, PREVIEW_SIDE / bitmap.height)
    small = bitmap.resize(max(1, int(bitmap.width * scale)), max(1, int(bitmap.height * scale)), method="box")
    return Image(small, protocol="auto")


def vector(data: bytes, size: int) -> Node:
    """An SVG: Image reads it (and refuses one too large or with a DTD, shown as its message)."""
    if size > MAX_IMAGE_BYTES:
        return message(f"image too large to preview here ({human(size)})")
    return Image(data, protocol="auto")


def read_limit(path: Path, draw: bool) -> int:
    suffix = path.suffix.lower()
    if suffix in DRAWN:
        return MAX_IMAGE_BYTES + 1 if draw else SNIFF
    return JPEG_SCAN if suffix in (".jpg", ".jpeg") else MAX_PREVIEW


def preview(root: Path, path: Path, hidden: bool = False, *, draw: bool = True) -> Node:
    """The preview node; `draw=False` leaves images undecoded (cheap enough to build on every frame)."""
    note = link_note(root, path)
    if note is not None:
        return note
    if path.is_dir():
        return folder_summary(path, hidden)
    try:
        head = read_head(path, read_limit(path, draw))
    except OSError as e:
        return message(f"could not read it: {e.strerror or e}", "$error")
    if head is None:
        return message("not a regular file (a pipe, socket or device): not read")
    if path.suffix.lower() not in DRAWN:
        return content(path, *head)
    if not draw:
        return message("image: drawn when it is marked in the tree")
    return vector(*head) if path.suffix.lower() == VECTOR else picture(*head)


def content(path: Path, data: bytes, size: int) -> Node:
    image = image_kind(path, data[:SNIFF] if not data.startswith(b"\xff\xd8") else data)
    if image is not None:
        return image_note(*image)
    if b"\0" in data[:MAX_PREVIEW]:
        return hex_dump(data, size)
    text = data[:MAX_PREVIEW].decode("utf-8", errors="replace")
    if path.suffix.lower() in (".md", ".markdown"):
        return Markdown(text)
    return Code(text, path.suffix[1:].lower() or None)


def preview_key(root: Path, key: str) -> Node:
    """The finder's preview: it is built on every frame, so images are not decoded."""
    return preview(root, root / key, draw=False)
