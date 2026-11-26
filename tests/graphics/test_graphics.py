"""Graphics: Canvas, PNG/PPM decoder, Image, Pixels, QR Code (with an independent decoder) and Plot."""

import base64
import struct
import zlib

import pytest

from tuitela.graphics.canvas import Canvas, half_block
from tuitela.graphics.image import MAX_PIXELS, Bitmap, Image, Pixels, decode_png, decode_ppm, kitty_escape
from tuitela.graphics.plot import Plot, nice_step, nice_ticks
from tuitela.graphics.qrcode import (
    EC_BLOCKS,
    LEVELS,
    QRCode,
    format_bits,
    penalty,
    qr_matrix,
    rs_generator,
    rs_remainder,
    version_bits,
)
from tuitela.render.node import render, render_to_string
from tuitela.render.style import Style, cell_style
from tuitela.render.theme import current_theme

# ---------------------------------------------------------------- canvas


def test_canvas_is_immutable():
    base = Canvas(4, 2)
    drawn = base.line(0, 0, 7, 7, "$primary")
    assert base.shapes == ()
    assert len(drawn.shapes) == 1
    assert drawn is not base


def test_canvas_braille_line_uses_two_by_four_dots():
    buf = render(Canvas(2, 1).line(0, 0, 3, 0, "#ff0000"), 2, 1)
    assert buf.chars[:2] == ["⠉", "⠉"]
    assert buf.styles[0][0] == cell_style("#ff0000", None, 0)[0]


def test_canvas_braille_later_shape_wins_shared_cell():
    canvas = Canvas(1, 1).point(0, 0, "#ff0000").point(1, 3, "#00ff00")
    buf = render(canvas, 1, 1)
    assert buf.chars[0] == chr(0x2800 | 0x01 | 0x80)
    assert buf.styles[0][0] == cell_style("#00ff00", None, 0)[0]


def test_canvas_block_mode_fits_two_colors_in_one_cell():
    canvas = Canvas(1, 1, mode="block").point(0, 0, "#ff0000").point(0, 1, "#0000ff")
    buf = render(canvas, 1, 1)
    assert buf.chars[0] == "▀"
    assert buf.styles[0][:2] == cell_style("#ff0000", "#0000ff", 0)[:2]


def test_canvas_block_mode_single_halves():
    top = render(Canvas(1, 1, mode="block").point(0, 0, "#ff0000"), 1, 1)
    bottom = render(Canvas(1, 1, mode="block").point(0, 1, "#ff0000"), 1, 1)
    full = render(Canvas(1, 1, mode="block").fill_rect(0, 0, 1, 2, "#ff0000"), 1, 1)
    assert (top.chars[0], bottom.chars[0], full.chars[0]) == ("▀", "▄", "█")


def test_canvas_char_mode_uses_given_char():
    text = render_to_string(Canvas(3, 3, mode="char").rect(0, 0, 3, 3, "$primary", char="#"), 3, 3)
    assert text == "###\n# #\n###"


def test_canvas_circle_and_polygon_are_symmetric():
    circle = render_to_string(Canvas(5, 5, mode="char").circle(2, 2, 2, "$primary", char="o"), 5, 5)
    lines = circle.split("\n")
    assert lines == list(reversed(lines))
    assert lines[0].strip() == "ooo"
    tri = render_to_string(Canvas(5, 3, mode="char").polygon(((0, 2), (2, 0), (4, 2)), "$primary", char="*"), 5, 3)
    assert tri.split("\n")[2] == "*****"


def test_canvas_text_goes_on_top_in_cells():
    canvas = Canvas(6, 1, mode="char").line(0, 0, 5, 0, "$primary", char="-").text(1, 0, "hi", "$warning")
    assert render_to_string(canvas, 6, 1) == "-hi---"


def test_canvas_clips_outside_points():
    assert render_to_string(Canvas(2, 1).line(-10, -10, -1, -1, "$primary"), 2, 1) == ""


def test_canvas_validates_inputs():
    with pytest.raises(ValueError, match="mode"):
        Canvas(2, 2, mode="pixel")  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="width"):
        Canvas(0, 2)
    with pytest.raises(ValueError, match="color"):
        Canvas(2, 2).point(0, 0, "#zz0000")
    with pytest.raises(ValueError, match="char"):
        Canvas(2, 2, mode="char").point(0, 0, "$primary", char="ab")
    with pytest.raises(ValueError, match="radius"):
        Canvas(2, 2).circle(0, 0, -1, "$primary")


def test_canvas_resolution_and_measure():
    assert Canvas(3, 2).resolution == (6, 8)
    assert Canvas(3, 2, mode="block").resolution == (3, 4)
    assert Canvas(3, 2, mode="char").resolution == (3, 2)
    assert Canvas(30, 4).measure(10) == (10, 4)


def test_half_block_rules():
    assert half_block(None, None) is None
    assert half_block("#ff0000", "#ff0000") == ("█", "#ff0000", None)
    assert half_block("#ff0000", None) == ("▀", "#ff0000", None)
    assert half_block(None, "#ff0000") == ("▄", "#ff0000", None)
    assert half_block("#ff0000", "#0000ff") == ("▀", "#ff0000", "#0000ff")


# ---------------------------------------------------------------- PNG: minimal encoder for the tests

PNG_SIG = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def chunk(kind: bytes, body: bytes, crc: int | None = None) -> bytes:
    value = zlib.crc32(kind + body) if crc is None else crc
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", value)


def paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def filter_line(kind: int, line: bytes, prior: bytes, bpp: int) -> bytes:
    out = bytearray()
    for i, value in enumerate(line):
        left = line[i - bpp] if i >= bpp else 0
        up = prior[i]
        up_left = prior[i - bpp] if i >= bpp else 0
        predictor = (0, left, up, (left + up) // 2, paeth(left, up, up_left))[kind]
        out.append((value - predictor) & 0xFF)
    return bytes([kind]) + bytes(out)


def encode_png(width, height, color_type, lines, *, filters=(0, 1, 2, 3, 4), extra=(), depth=8, interlace=0):
    bpp = CHANNELS[color_type]
    prior = bytes(width * bpp)
    raw = b""
    for y, line in enumerate(lines):
        raw += filter_line(filters[y % len(filters)], line, prior, bpp)
        prior = line
    ihdr = struct.pack(">IIBBBBB", width, height, depth, color_type, 0, 0, interlace)
    body = chunk(b"IHDR", ihdr) + b"".join(extra) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return PNG_SIG + body


SIZE = 5  # 5 rows: one per filter


def sample(channels: int) -> list[bytes]:
    return [bytes((x * 37 + y * 91 + c * 53) % 256 for x in range(SIZE) for c in range(channels)) for y in range(SIZE)]


def expected_rgba(color_type: int, lines: list[bytes], palette=None, alpha=None) -> bytes:
    out = bytearray()
    for line in lines:
        for x in range(SIZE):
            if color_type == 0:
                g = line[x]
                out += bytes((g, g, g, 255))
            elif color_type == 2:
                out += line[x * 3 : x * 3 + 3] + b"\xff"
            elif color_type == 3:
                assert palette is not None and alpha is not None
                i = line[x]
                out += bytes(palette[i]) + bytes((alpha[i] if i < len(alpha) else 255,))
            elif color_type == 4:
                g, a = line[x * 2], line[x * 2 + 1]
                out += bytes((g, g, g, a))
            else:
                out += line[x * 4 : x * 4 + 4]
    return bytes(out)


@pytest.mark.parametrize("color_type", [0, 2, 4, 6])
def test_png_decodes_color_types_with_all_filters(color_type):
    lines = sample(CHANNELS[color_type])
    bmp = decode_png(encode_png(SIZE, SIZE, color_type, lines))
    assert (bmp.width, bmp.height) == (SIZE, SIZE)
    assert bmp.data == expected_rgba(color_type, lines)


def test_png_decodes_palette_with_transparency():
    palette = [(i * 10, 255 - i * 10, i * 3) for i in range(SIZE * SIZE)]
    alpha = bytes(range(0, 200, 20))  # only the first entries have alpha
    lines = [bytes(y * SIZE + x for x in range(SIZE)) for y in range(SIZE)]
    extra = (chunk(b"PLTE", b"".join(bytes(p) for p in palette)), chunk(b"tRNS", alpha))
    bmp = decode_png(encode_png(SIZE, SIZE, 3, lines, extra=extra))
    assert bmp.data == expected_rgba(3, lines, palette, alpha)


@pytest.mark.parametrize("kind", [0, 1, 2, 3, 4])
def test_png_each_filter_alone(kind):
    lines = sample(3)
    assert decode_png(encode_png(SIZE, SIZE, 2, lines, filters=(kind,))).data == expected_rgba(2, lines)


def test_png_split_idat_chunks():
    lines = sample(4)
    png = encode_png(SIZE, SIZE, 6, lines)
    start = png.index(b"IDAT") - 4
    (length,) = struct.unpack(">I", png[start : start + 4])
    payload = png[start + 8 : start + 8 + length]
    split = chunk(b"IDAT", payload[:3]) + chunk(b"IDAT", payload[3:])
    rebuilt = png[:start] + split + png[start + 12 + length :]
    assert decode_png(rebuilt).data == expected_rgba(6, lines)


def corrupt_crc(png: bytes) -> bytes:
    i = png.index(b"IDAT") + 4
    return png[:i] + bytes((png[i] ^ 0xFF,)) + png[i + 1 :]


def ihdr_only(width, height, depth=8, color_type=2, interlace=0) -> bytes:
    return PNG_SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, color_type, 0, 0, interlace))


@pytest.mark.parametrize(("data", "message"), [
    (b"GIF89a", "signature"),
    (corrupt_crc(encode_png(SIZE, SIZE, 2, sample(3))), "CRC"),
    (ihdr_only(2, 2, depth=16), "16"),
    (ihdr_only(2, 2, interlace=1), "interlaced"),
    (ihdr_only(2, 2, color_type=5), "color type"),
    (ihdr_only(MAX_PIXELS, 2), "too large"),
    (ihdr_only(0, 2), "dimens"),
    (PNG_SIG + struct.pack(">I", 1000) + b"IHDR" + b"\x00" * 13, "past the end"),
    (encode_png(SIZE, SIZE, 2, sample(3))[:-12], "IEND"),
    (PNG_SIG + chunk(b"IEND", b""), "IHDR"),
    (ihdr_only(2, 2) + chunk(b"IEND", b""), "IDAT"),
])
def test_png_rejects_bad_input(data, message):
    with pytest.raises(ValueError, match=message):
        decode_png(data)


def test_png_rejects_wrong_data_size_and_bad_filter():
    short = encode_png(SIZE, SIZE, 2, sample(3)[:-1])  # IHDR says 5 rows, IDAT has 4
    with pytest.raises(ValueError, match="data size"):
        decode_png(short)
    bad = bytearray(b"".join(bytes((7,)) + line for line in sample(3)))
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    png = PNG_SIG + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(bad))) + chunk(b"IEND", b"")
    with pytest.raises(ValueError, match="filter"):
        decode_png(png)


def test_png_rejects_palette_problems():
    lines = [bytes((9,) * SIZE)] * SIZE
    with pytest.raises(ValueError, match="PLTE"):
        decode_png(encode_png(SIZE, SIZE, 3, lines))
    with pytest.raises(ValueError, match="palette"):
        decode_png(encode_png(SIZE, SIZE, 3, lines, extra=(chunk(b"PLTE", b"\x00" * 6),)))


# ---------------------------------------------------------------- PPM and Bitmap


def test_ppm_binary_and_ascii():
    p6 = b"P6\n# comment\n2 1\n255\n" + bytes((255, 0, 0, 0, 0, 255))
    p3 = b"P3 2 1 15\n15 0 0  0 0 15\n"
    expected = bytes((255, 0, 0, 255, 0, 0, 255, 255))
    assert decode_ppm(p6).data == expected
    assert decode_ppm(p3).data == expected


@pytest.mark.parametrize(("data", "message"), [
    (b"P5 1 1 255\n\x00", "P6"),
    (b"P6 1 1 65535\n\x00\x00", "8 bits"),
    (b"P6 2 2 255\n\x00", "data size"),
    (b"P6 2", "header"),
])
def test_ppm_rejects_bad_input(data, message):
    with pytest.raises(ValueError, match=message):
        decode_ppm(data)


def test_bitmap_from_rows_and_validation():
    bmp = Bitmap.from_rows([[(1, 2, 3), (4, 5, 6, 7)]])
    assert bmp.data == bytes((1, 2, 3, 255, 4, 5, 6, 7))
    assert bmp.pixel(1, 0) == (4, 5, 6, 7)
    with pytest.raises(ValueError, match="same length"):
        Bitmap.from_rows([[(0, 0, 0)], [(0, 0, 0), (0, 0, 0)]])
    with pytest.raises(ValueError, match="bytes"):
        Bitmap(2, 2, b"\x00")


def test_bitmap_resize_nearest_and_box():
    bmp = Bitmap.from_rows([[(0, 0, 0), (100, 100, 100)], [(200, 200, 200), (40, 40, 40)]])
    assert bmp.resize(4, 4).pixel(3, 0) == (100, 100, 100, 255)
    assert bmp.resize(1, 1, method="box").pixel(0, 0) == (85, 85, 85, 255)
    assert bmp.resize(2, 2) is bmp
    with pytest.raises(ValueError, match="method"):
        bmp.resize(1, 1, method="cubic")


# ---------------------------------------------------------------- Image, Pixels, kitty


def red_over_blue() -> bytes:
    return encode_png(1, 2, 2, [b"\xff\x00\x00", b"\x00\x00\xff"])


def test_image_blocks_put_two_pixels_per_cell():
    buf = render(Image(red_over_blue()), 1, 1)
    assert buf.chars[0] == "▀"
    assert buf.styles[0][:2] == cell_style("#ff0000", "#0000ff", 0)[:2]


def test_image_keeps_aspect_ratio():
    bmp = Bitmap.from_rows([[(255, 0, 0)] * 4] * 4)
    assert render_to_string(Image(bmp), 10, 10) == "████\n████"
    assert Image(bmp).measure(2) == (2, 1)


def test_image_blends_alpha_over_theme_background():
    bmp = Bitmap.from_rows([[(255, 0, 0, 0)], [(255, 0, 0, 0)]])
    buf = render(Image(bmp), 1, 1)
    assert buf.styles[0][0] == cell_style(current_theme().bg, None, 0)[0]


def test_image_reads_path_and_reports_errors(tmp_path):
    path = tmp_path / "a.png"
    path.write_bytes(red_over_blue())
    assert render(Image(str(path)), 1, 1).chars[0] == "▀"
    missing = render_to_string(Image(tmp_path / "missing.png"), 400, 2)
    assert "image" in missing and "missing.png" in missing
    (tmp_path / "bad.png").write_bytes(b"junk")
    assert "format" in render_to_string(Image(tmp_path / "bad.png"), 400, 2)


def test_image_validates_protocol():
    with pytest.raises(ValueError, match="protocol"):
        Image(b"", protocol="sixel")  # ty: ignore[invalid-argument-type]


def test_kitty_escape_chunks_base64_payload():
    data = bytes(range(256)) * 20
    out = kitty_escape(data, 10, 5)
    parts = out.split("\x1b\\")[:-1]
    assert len(parts) > 1
    assert parts[0].startswith("\x1b_Ga=T,f=100,c=10,r=5,q=2,m=1;")
    assert parts[-1].startswith("\x1b_Gm=0;")
    payload = "".join(p.split(";", 1)[1] for p in parts)
    assert base64.b64decode(payload) == data
    with pytest.raises(ValueError, match="cols"):
        kitty_escape(data, 0, 5)


def test_pixels_from_string_and_grid():
    art = Pixels("#.\n.#", {"#": "#ff0000", ".": None})
    buf = render(art, 2, 1)
    assert buf.chars[:2] == ["▀", "▄"]
    grid = Pixels([["#00ff00", "#00ff00"], ["#00ff00", None]])
    assert render_to_string(grid, 2, 1) == "█▀"
    assert grid.measure(80) == (2, 1)
    with pytest.raises(ValueError, match="'x'"):
        Pixels("x", {"#": "#ff0000"})


# ---------------------------------------------------------------- QR: independent GF(256) for the tests


def gf_tables() -> tuple[list[int], list[int]]:
    exp, log = [0] * 512, [0] * 256
    x = 1
    for i in range(255):
        exp[i], log[x] = x, i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    return exp, log


EXP, LOG = gf_tables()


def gf_mul(a: int, b: int) -> int:
    return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]


# published coefficients (exponents of alpha) of the generator polynomials
PUBLISHED_GENERATORS = {
    7: (0, 87, 229, 146, 149, 238, 102, 21),
    10: (0, 251, 67, 46, 61, 118, 70, 64, 94, 32, 45),
    13: (0, 74, 152, 176, 100, 86, 100, 106, 104, 130, 218, 206, 140, 78),
    17: (0, 43, 139, 206, 78, 43, 239, 123, 206, 214, 147, 24, 99, 150, 39, 243, 163, 136),
}


@pytest.mark.parametrize("degree", sorted(PUBLISHED_GENERATORS))
def test_rs_generator_matches_published(degree):
    assert rs_generator(degree) == tuple(EXP[e] for e in PUBLISHED_GENERATORS[degree])


def test_rs_remainder_hello_world_1m():
    data = (32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17)
    assert rs_remainder(data, 10) == (196, 35, 39, 119, 235, 215, 231, 226, 93, 23)


PUBLISHED_FORMAT = {
    "L": ("111011111000100", "111001011110011", "111110110101010", "111100010011101",
          "110011000101111", "110001100011000", "110110001000001", "110100101110110"),
    "M": ("101010000010010", "101000100100101", "101111001111100", "101101101001011",
          "100010111111001", "100000011001110", "100111110010111", "100101010100000"),
    "Q": ("011010101011111", "011000001101000", "011111100110001", "011101000000110",
          "010010010110100", "010000110000011", "010111011011010", "010101111101101"),
    "H": ("001011010001001", "001001110111110", "001110011100111", "001100111010000",
          "000011101100010", "000001001010101", "000110100001100", "000100000111011"),
}
PUBLISHED_VERSION = {7: "000111110010010100", 8: "001000010110111100", 9: "001001101010011001",
                     10: "001010010011010011"}
FORMAT_LOOKUP = {int(bits, 2): (level, mask) for level, row in PUBLISHED_FORMAT.items()
                 for mask, bits in enumerate(row)}


@pytest.mark.parametrize("level", LEVELS)
def test_format_bits_match_published_table(level):
    assert tuple(format(format_bits(level, m), "015b") for m in range(8)) == PUBLISHED_FORMAT[level]


def test_version_bits_match_published_table():
    for version, bits in PUBLISHED_VERSION.items():
        assert format(version_bits(version), "018b") == bits


# published byte capacity (byte mode), versions 1 to 10
PUBLISHED_BYTE_CAPACITY = {
    "L": (17, 32, 53, 78, 106, 134, 154, 192, 230, 271),
    "M": (14, 26, 42, 62, 84, 106, 122, 152, 180, 213),
    "Q": (11, 20, 32, 46, 60, 74, 86, 108, 130, 151),
    "H": (7, 14, 24, 34, 44, 58, 64, 84, 98, 119),
}
ALIGN = {1: (), 2: (6, 18), 3: (6, 22), 4: (6, 26), 5: (6, 30), 6: (6, 34), 7: (6, 22, 38),
         8: (6, 24, 42), 9: (6, 26, 46), 10: (6, 28, 50)}
REMAINDER_BITS = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0}
MASKS = (
    lambda i, j: (i + j) % 2 == 0,
    lambda i, j: i % 2 == 0,
    lambda i, j: j % 3 == 0,
    lambda i, j: (i + j) % 3 == 0,
    lambda i, j: (i // 2 + j // 3) % 2 == 0,
    lambda i, j: (i * j) % 2 + (i * j) % 3 == 0,
    lambda i, j: ((i * j) % 2 + (i * j) % 3) % 2 == 0,
    lambda i, j: ((i + j) % 2 + (i * j) % 3) % 2 == 0,
)


@pytest.mark.parametrize("level", LEVELS)
def test_byte_capacity_per_version(level):
    for version, capacity in enumerate(PUBLISHED_BYTE_CAPACITY[level], start=1):
        assert len(qr_matrix("a" * capacity, level=level)) == 17 + 4 * version
        if version < 10:
            assert len(qr_matrix("a" * (capacity + 1), level=level)) > 17 + 4 * version
    with pytest.raises(ValueError, match="version 10"):
        qr_matrix("a" * (PUBLISHED_BYTE_CAPACITY[level][-1] + 1), level=level)


def test_qr_validates_level_and_mask():
    with pytest.raises(ValueError, match="level"):
        qr_matrix("hi", level="X")
    with pytest.raises(ValueError, match="mask"):
        qr_matrix("hi", mask=8)


def assert_finder(m, top, left):
    for r in range(7):
        for c in range(7):
            ring = max(abs(r - 3), abs(c - 3))
            assert m[top + r][left + c] == (ring != 2), (top + r, left + c)


def assert_alignment(m, r: int, c: int) -> None:
    """An alignment pattern centered at (r, c): a dark square, a light ring and a dark dot."""
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            assert m[r + dr][c + dc] == (max(abs(dr), abs(dc)) != 1)


@pytest.mark.parametrize("version", [1, 2, 7, 10])
def test_function_patterns_at_standard_coordinates(version):
    text = "x" * PUBLISHED_BYTE_CAPACITY["L"][version - 1]
    m = qr_matrix(text, level="L")
    n = len(m)
    assert n == 17 + 4 * version
    for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):
        assert_finder(m, top, left)
    for i in range(8):  # light separators
        assert not m[7][i] and not m[i][7] and not m[7][n - 1 - i] and not m[n - 8][i]
    for i in range(8, n - 8):  # timing patterns
        assert m[6][i] == (i % 2 == 0) and m[i][6] == (i % 2 == 0)
    assert m[4 * version + 9][8]  # dark module
    centers = ALIGN[version]
    finders = ((6, 6), (6, centers[-1]), (centers[-1], 6)) if centers else ()  # no alignment over a finder
    for r, c in ((r, c) for r in centers for c in centers if (r, c) not in finders):
        assert_alignment(m, r, c)


def test_penalty_of_all_dark_matrix():
    dark = tuple(tuple([True] * 21) for _ in range(21))
    # N1: 42 rows/columns * (3 + 16); N2: 400 blocks * 3; N3: 0; N4: 100% dark -> 10 * 10
    assert penalty(dark) == 42 * 19 + 400 * 3 + 100


def test_penalty_finds_finder_like_pattern():
    row = (True, False, True, True, True, False, True, False, False, False, False)
    base = tuple(tuple(row) for _ in range(1))
    assert penalty(base) >= 40


# ---------------------------------------------------------------- QR: independent decoder


def reserved_map(version: int) -> list[list[bool]]:
    n = 17 + 4 * version
    res = [[False] * n for _ in range(n)]

    def mark(top, left, h, w):
        for r in range(max(0, top), min(n, top + h)):
            for c in range(max(0, left), min(n, left + w)):
                res[r][c] = True

    mark(0, 0, 9, 9)
    mark(0, n - 8, 9, 8)
    mark(n - 8, 0, 8, 9)
    mark(6, 0, 1, n)
    mark(0, 6, n, 1)
    centers = ALIGN[version]
    for r in centers:
        for c in centers:
            if (r, c) not in ((6, 6), (6, centers[-1]), (centers[-1], 6)):
                mark(r - 2, c - 2, 5, 5)
    if version >= 7:
        mark(0, n - 11, 6, 3)
        mark(n - 11, 0, 3, 6)
    return res


def bits_to_int(bits) -> int:
    value = 0
    for b in bits:
        value = value << 1 | int(b)
    return value


def read_format(m) -> tuple[str, int]:
    n = len(m)
    first = [m[8][c] for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [m[r][8] for r in (7, 5, 4, 3, 2, 1, 0)]
    second = [m[r][8] for r in range(n - 1, n - 8, -1)] + [m[8][c] for c in range(n - 8, n)]
    assert first == second
    return FORMAT_LOOKUP[bits_to_int(first)]


def read_version(m) -> int:
    n = len(m)
    low_first = [m[i // 3][n - 11 + i % 3] for i in range(18)]
    other = [m[n - 11 + i % 3][i // 3] for i in range(18)]
    assert low_first == other
    return bits_to_int(reversed(low_first))


def read_codewords(m, version: int, mask: int) -> list[int]:
    n = len(m)
    res = reserved_map(version)
    bits, upward, col = [], True, n - 1
    while col > 0:
        if col == 6:
            col -= 1
        for r in (range(n - 1, -1, -1) if upward else range(n)):
            for c in (col, col - 1):
                if not res[r][c]:
                    bits.append(m[r][c] ^ MASKS[mask](r, c))
        upward = not upward
        col -= 2
    assert len(bits) % 8 == REMAINDER_BITS[version]
    return [bits_to_int(bits[i : i + 8]) for i in range(0, len(bits) - REMAINDER_BITS[version], 8)]


def deinterleave(codewords: list[int], version: int, level: str) -> list[list[int]]:
    ec, n1, d1, n2, d2 = EC_BLOCKS[version - 1][LEVELS.index(level)]
    sizes = [d1] * n1 + [d2] * n2
    blocks: list[list[int]] = [[] for _ in sizes]
    it = iter(codewords)
    for i in range(max(sizes)):
        for b, size in enumerate(sizes):
            if i < size:
                blocks[b].append(next(it))
    for _ in range(ec):
        for block in blocks:
            block.append(next(it))
    assert next(it, None) is None
    return blocks


def syndromes_zero(block: list[int], ec: int) -> bool:
    for i in range(ec):
        acc = 0
        for value in block:
            acc = gf_mul(acc, EXP[i]) ^ value
        if acc:
            return False
    return True


def decode_qr(m) -> tuple[str, str, int]:
    n = len(m)
    version = (n - 17) // 4
    if version >= 7:
        assert read_version(m) == int(PUBLISHED_VERSION[version], 2)
    level, mask = read_format(m)
    ec = EC_BLOCKS[version - 1][LEVELS.index(level)][0]
    blocks = deinterleave(read_codewords(m, version, mask), version, level)
    assert all(syndromes_zero(b, ec) for b in blocks)
    data = [v for b in blocks for v in b[: len(b) - ec]]
    bits = "".join(format(v, "08b") for v in data)
    assert bits[:4] == "0100"
    count_bits = 8 if version < 10 else 16
    count = int(bits[4 : 4 + count_bits], 2)
    start = 4 + count_bits
    raw = bytes(int(bits[start + 8 * i : start + 8 * i + 8], 2) for i in range(count))
    return raw.decode("utf-8"), level, mask


ROUND_TRIP = ["a", "HELLO WORLD", "https://example.com/tuitela", "ção ✓ olá mundo — teste", "x" * 60,
              "0123456789" * 12, "y" * 150, "z" * 210]


@pytest.mark.parametrize("text", ROUND_TRIP)
@pytest.mark.parametrize("level", LEVELS)
def test_qr_round_trip_independent_decoder(text, level):
    if len(text.encode()) > PUBLISHED_BYTE_CAPACITY[level][-1]:
        pytest.skip("does not fit at this level")
    decoded, got_level, _ = decode_qr(qr_matrix(text, level=level))
    assert (decoded, got_level) == (text, level)


@pytest.mark.parametrize("mask", range(8))
def test_qr_round_trip_every_mask(mask):
    for text in ("tuitela", "p" * 100):
        decoded, _, got_mask = decode_qr(qr_matrix(text, level="Q", mask=mask))
        assert (decoded, got_mask) == (text, mask)


def test_qr_capacity_matches_module_count():
    for version in range(1, 11):
        free = sum(not v for row in reserved_map(version) for v in row)
        for level_blocks in EC_BLOCKS[version - 1]:
            ec, n1, d1, n2, d2 = level_blocks
            total = n1 * (d1 + ec) + n2 * (d2 + ec)
            assert free == total * 8 + REMAINDER_BITS[version]


def test_qrcode_widget_half_blocks_black_on_white():
    widget = QRCode("tuitela", quiet_zone=2)
    size = len(qr_matrix("tuitela")) + 4
    assert widget.measure(200) == (size, (size + 1) // 2)
    buf = render(widget, size, (size + 1) // 2)
    assert buf.chars[0] == " "
    assert buf.styles[0][:2] == cell_style("#000000", "#ffffff", 0)[:2]
    # the corner of the finder pattern sits on row 1 (modules 2 and 3), column 2
    assert buf.chars[size + 2] == "█"
    styled = render(QRCode("tuitela", style=Style(fg="#112233")), size, (size + 1) // 2)
    assert styled.styles[0][0] == cell_style("#112233", None, 0)[0]
    with pytest.raises(ValueError, match="quiet_zone"):
        QRCode("tuitela", quiet_zone=-1)


# ---------------------------------------------------------------- plot


def test_nice_step_and_ticks():
    assert nice_step(10, 5) == 2
    assert nice_step(0.7, 5) == 0.2
    assert nice_step(1000, 4) == 500
    assert nice_ticks(0, 10, 2) == (0, 2, 4, 6, 8, 10)
    assert nice_ticks(-0.3, 0.3, 0.2) == (-0.2, 0, 0.2)


def test_plot_is_immutable_and_draws_axes():
    base = Plot(title="cpu")
    plot = base.line([0, 1, 2, 3], [0, 5, 2, 10], label="cpu")
    assert base.series == () and len(plot.series) == 1
    text = render_to_string(plot, 40, 12)
    lines = text.split("\n")
    assert lines[0].strip() == "cpu"
    assert "└" in text and "┤" in text
    assert "10" in text and "0" in text
    assert "cpu" in lines[-1]
    assert any(0x2800 < ord(ch) <= 0x28FF for ch in text)


def test_plot_handles_empty_single_and_constant():
    for plot in (Plot(), Plot().line([], []), Plot().scatter([3], [3]), Plot().line([1, 2, 3], [5, 5, 5])):
        assert render_to_string(plot, 30, 10)


def test_plot_series_kinds_and_limits():
    plot = (Plot(xlim=(0, 10), ylim=(0, 100))
            .step([0, 5, 10], [10, 50, 90], color="$secondary")
            .scatter([1, 2], [20, 30], color="$warning"))
    text = render_to_string(plot, 40, 10)
    assert "100" in text
    with pytest.raises(ValueError, match="xlim"):
        Plot(xlim=(5, 5))
    with pytest.raises(ValueError, match="same length"):
        Plot().line([1, 2], [1])
    with pytest.raises(ValueError, match="finite"):
        Plot().line([1, 2], [1, float("nan")])


def test_plot_bars_with_labels_use_eighth_blocks():
    text = render_to_string(Plot().bars([1, 2, 4], ["a", "b", "c"]), 30, 10)
    assert "█" in text
    assert set(text.split("\n")[-1].split()) >= {"a", "b", "c"}
    with pytest.raises(ValueError, match="labels"):
        Plot().bars([1, 2], ["a"])
    with pytest.raises(ValueError, match=">= 0"):
        Plot().bars([-1])


def test_plot_histogram_bins():
    plot = Plot().histogram([1, 1, 1, 2, 3, 10], bins=3, label="h")
    heights = [h for _, _, h in plot.series[0].bars]
    assert heights == [5, 0, 1]
    assert render_to_string(plot, 30, 10)
    with pytest.raises(ValueError, match="bins"):
        Plot().histogram([1], bins=0)


def test_plot_line_without_xs_uses_indexes():
    assert Plot().line([3, 1, 2]).series[0].points == ((0, 3), (1, 1), (2, 2))
