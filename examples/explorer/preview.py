"""The preview of the marked entry: images, Markdown, highlighted code, a hex dump for binaries, folder summaries.

PNG and PPM are drawn with the library's own decoder (in real pixels on terminals with the kitty graphics protocol,
in half blocks elsewhere); JPEG, GIF, BMP and WebP show their size only, since decoding them needs a dependency.
"""

from __future__ import annotations

import struct
from pathlib import Path

from explorer.files import human, inside, is_folder, listing
from tuitela import Code, Image, Markdown, Node, Text, col

MAX_PREVIEW = 40_000  # bytes of text shown
HEX_BYTES = 4096  # bytes shown in the hex dump
HEX_ROW = 16
PRINTABLE = range(0x20, 0x7F)
DRAWN = (".png", ".ppm", ".pnm")
SNIFF = 32  # bytes read to tell a binary or an image header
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
    if data[:4] == b"GIF8":
        return "GIF", gif_size(data)
    if data[:2] == b"\xff\xd8":
        return "JPEG", jpeg_size(data)
    if data[:2] == b"BM" and path.suffix.lower() == ".bmp":
        return "BMP", bmp_size(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WebP", None
    return None


def image_note(kind: str, size: tuple[int, int] | None) -> Node:
    dims = f" · {size[0]} × {size[1]} pixels" if size else ""
    return col(Text((f"{kind} image", "bold"), (dims, "")),
               message("Only PNG and PPM are drawn (no extra dependency): this shows the size only."))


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
    return col(*rows, *more)


# ---------------------------------------------------------------- preview


def folder_summary(path: Path, hidden: bool) -> Node:
    entries = listing(path, hidden)
    folders = sum(is_folder(e) for e in entries)
    return message(f"folder with {folders} folders and {len(entries) - folders} files"
                   if entries else "empty folder")


def link_note(root: Path, path: Path) -> Node | None:
    """A link that leads out of the root is not followed: show where it points instead."""
    if path.is_symlink() and not inside(root, path):
        return message("link to a place outside the opened folder: not followed", "$warning")
    if path.is_symlink() and path.is_dir():
        return message("link to a folder: not opened (it may loop)")
    return None


def preview(root: Path, path: Path, hidden: bool = False) -> Node:
    note = link_note(root, path)
    if note is not None:
        return note
    if path.is_dir():
        return folder_summary(path, hidden)
    if path.suffix.lower() in DRAWN:
        return Image(path, protocol="auto")
    try:
        with path.open("rb") as f:
            data = f.read(max(MAX_PREVIEW, JPEG_SCAN) if path.suffix.lower() in (".jpg", ".jpeg") else MAX_PREVIEW)
        size = path.stat().st_size
    except OSError as e:
        return message(f"could not read it: {e.strerror or e}", "$error")
    return content(path, data, size)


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
    return preview(root, root / key)
