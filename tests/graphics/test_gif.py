"""GIF decoding: GIFs built by hand (an LZW encoder below), color tables, transparency, interlace and bad files."""

import struct

import pytest

from tuitela.graphics.gif import read_gif
from tuitela.graphics.image import MAX_PIXELS, Image, decode_gif, load_bitmap
from tuitela.render.node import render
from tuitela.widget import decode_gif as kit_decode_gif

RED, GREEN, BLUE, WHITE = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)
PALETTE = (RED, GREEN, BLUE, WHITE)
TABLE_FLAG, INTERLACE_FLAG = 0x80, 0x40
MAX_CODES = 4096
FRAME_DATA = 36  # bytes before the LZW data of a gif() with no extension or local table
# the smallest transparent GIF of the web: 1x1, a 2-color table, index 0 transparent
PIXEL = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00"
         b",\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")


def lzw(indices: list[int], root: int) -> bytes:
    """GIF's LZW, written the textbook way: codes grow from root + 1 bits up to 12, LSB first."""
    clear, end = 1 << root, (1 << root) + 1
    table = {bytes((i,)): i for i in range(clear)}
    size, next_code, word = root + 1, end + 1, b""
    codes = [(clear, size)]
    for i in indices:
        grown = word + bytes((i,))
        if grown in table:
            word = grown
            continue
        codes.append((table[word], size))
        if next_code < MAX_CODES:
            table[grown] = next_code
            next_code += 1
            size += next_code > 1 << size and size < 12
        word = bytes((i,))
    codes += [(table[word], size), (end, size)]
    bits = held = 0
    out = bytearray()
    for code, width in codes:
        bits |= code << held
        held += width
        while held >= 8:
            out.append(bits & 0xFF)
            bits >>= 8
            held -= 8
    return bytes(out + (bytes((bits,)) if held else b""))


def blocks(data: bytes) -> bytes:
    return b"".join(bytes((len(data[i : i + 255]),)) + data[i : i + 255] for i in range(0, len(data), 255)) + b"\0"


def color_table(colors) -> tuple[bytes, int]:
    """The table padded to a power of two and its size bits."""
    bits = max(0, (len(colors) - 1).bit_length() - 1)
    padded = list(colors) + [(0, 0, 0)] * ((2 << bits) - len(colors))
    return b"".join(bytes(c) for c in padded), bits


def gif(width: int, height: int, rows: list[list[int]], *, local=None, transparent=None, interlace=False,
        at=(0, 0), root=2) -> bytes:
    """A GIF89a whose first frame is `rows`, at `at` on a width x height screen."""
    table, bits = color_table(PALETTE)
    head = b"GIF89a" + struct.pack("<HHBBB", width, height, TABLE_FLAG | bits, 0, 0) + table
    if transparent is not None:
        head += b"\x21\xf9\x04\x01\x00\x00" + bytes((transparent,)) + b"\0"
    order = list(range(len(rows)))
    if interlace:
        order = [y for first, step in ((0, 8), (4, 8), (2, 4), (1, 2)) for y in range(first, len(rows), step)]
    flags = INTERLACE_FLAG if interlace else 0
    frame_table = b""
    if local is not None:
        frame_table, local_bits = color_table(local)
        flags |= TABLE_FLAG | local_bits
    descriptor = b"\x2c" + struct.pack("<HHHHB", *at, len(rows[0]), len(rows), flags) + frame_table
    indices = [i for y in order for i in rows[y]]
    return head + descriptor + bytes((root,)) + blocks(lzw(indices, root)) + b"\x3b"


def pixels(data: bytes) -> list[tuple[int, ...]]:
    bmp = decode_gif(data)
    return [bmp.pixel(x, y) for y in range(bmp.height) for x in range(bmp.width)]


def test_a_frame_decodes_through_its_global_color_table():
    rows = [[0, 1, 2, 3], [3, 2, 1, 0]]
    assert pixels(gif(4, 2, rows)) == [(*PALETTE[i], 255) for row in rows for i in row]


def test_runs_and_repeats_use_the_whole_lzw_table():
    rows = [[0] * 60 + [1, 2, 3] * 20] * 3  # long runs: the code not yet in the table (KwKwK)
    assert pixels(gif(120, 3, rows)) == [(*PALETTE[i], 255) for row in rows for i in row]
    noisy = [[(x * 7919 + y * 104729) % 251 for x in range(128)] for y in range(128)]  # fills all 4096 codes
    bmp = read_gif(gif(128, 128, noisy, root=8), MAX_PIXELS)
    assert bmp[2][::4] == bytes(PALETTE[i][0] if i < 4 else 0 for row in noisy for i in row)


def test_clear_codes_past_the_pixels_are_not_read():
    clears = sum(4 << 3 * i for i in range(8)).to_bytes(3, "little")  # eight 3-bit clear codes
    endless = gif(2, 1, [[0, 1]])[:FRAME_DATA] + blocks(clears * 100_000) + b"\x3b"
    with pytest.raises(ValueError, match="truncated GIF: 0 pixels of 2"):
        decode_gif(endless)


def test_a_local_color_table_wins_over_the_global_one():
    assert pixels(gif(2, 1, [[0, 1]], local=[WHITE, BLUE])) == [(*WHITE, 255), (*BLUE, 255)]


def test_the_transparent_index_is_clear():
    assert pixels(gif(3, 1, [[0, 1, 0]], transparent=0)) == [(0, 0, 0, 0), (*GREEN, 255), (0, 0, 0, 0)]
    assert pixels(PIXEL) == [(0, 0, 0, 0)]


def test_interlaced_rows_come_back_in_order():
    rows = [[y % 4] * 2 for y in range(11)]  # every pass has rows
    assert pixels(gif(2, 11, rows, interlace=True)) == [(*PALETTE[y % 4], 255) for y in range(11) for _ in "ab"]


def test_a_frame_smaller_than_the_screen_leaves_the_rest_transparent():
    out = pixels(gif(3, 2, [[1, 1], [1, 1]], at=(2, 1)))  # the frame falls partly off the screen: clipped
    assert out == [(0, 0, 0, 0)] * 5 + [(*GREEN, 255)]


@pytest.mark.parametrize(("data", "reason"), [
    (b"GIF90a" + bytes(20), "missing signature"),
    (b"GIF89a" + struct.pack("<HHBBB", 4096, 4097, 0, 0, 0), "too large"),
    (b"GIF89a" + struct.pack("<HHBBB", 1, 1, 0, 0, 0) + b"\x3b", "no image"),
    (gif(4, 2, [[0, 1, 2, 3], [3, 2, 1, 0]])[:-12], "truncated"),
    (gif(2, 1, [[0, 1]])[:FRAME_DATA] + b"\x01\x3c\x00\x3b", "outside the table"),  # clear, then code 7
])
def test_bad_gifs_say_why(data, reason):
    with pytest.raises(ValueError, match=reason):
        decode_gif(data)


def test_image_draws_a_gif_and_the_widget_kit_exports_the_decoder():
    data = gif(2, 2, [[0, 0], [2, 2]])
    assert kit_decode_gif is decode_gif and load_bitmap(data) == decode_gif(data)
    buf = render(Image(data), 4, 2)
    assert buf.chars[:2] == ["▀", "▀"]
