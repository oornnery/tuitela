"""Imagens: decodificador PNG/PPM em Python puro, Bitmap, Image (meio-bloco) e Pixels (pixel art).

    Image("logo.png")                                   # caminho, bytes ou Bitmap
    Pixels("#.#\\n.#.", {"#": "$primary", ".": None})   # pixel art

PNG aceito: 8 bits, tipos de cor 0 (cinza), 2 (RGB), 3 (paleta, com tRNS), 4 (cinza+alfa) e
6 (RGBA), sem entrelaçamento, os cinco filtros. O resto (16 bits, 1/2/4 bits, Adam7, CRC errado,
mais de MAX_PIXELS pixels, chunks que passam do fim) levanta ValueError com o motivo.

Protocolo kitty: o buffer de células não carrega sequências de escape cruas, então
`Image(protocol="kitty")` por enquanto desenha em meio-bloco. `kitty_escape` já gera a sequência
APC; para usá-la o núcleo precisaria de um gancho: o Buffer guardar "imagens" (escape + Rect)
como guarda `floats`, e o App escrever essas sequências depois do diff do frame, com o cursor
posicionado no Rect (e apagar a imagem com `a=d` quando o Rect some ou muda).
"""

from __future__ import annotations

import base64
import math
import os
import struct
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Union

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node, Text
from ..render.style import CellStyle, Color, _rgb, cell_style, check_color, color_mode
from ..render.theme import current_theme
from .canvas import half_block

MAX_PIXELS = 4096 * 4096  # proteção contra bombas de descompressão
MAX_FILE_BYTES = 64 * 1024 * 1024
RGBA = 4
OPAQUE = 255
CHANNEL_MAX = 255
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PPM_MAGICS = (b"P6", b"P3")
CHUNK_HEAD = struct.Struct(">I4s")
CRC = struct.Struct(">I")
IHDR_FORMAT = struct.Struct(">IIBBBBB")
PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}  # tipo de cor -> bytes por pixel (8 bits)
PNG_DEPTH = 8
PALETTE_ENTRY = 3
FILTER_COUNT = 5
KITTY_CHUNK = 4096
PROTOCOLS = ("auto", "blocks", "kitty")
RESIZE_METHODS = ("nearest", "box")
HALVES = 2  # pixels por célula na vertical (meio-bloco)
PPM_HEADER_FIELDS = 3  # largura, altura, valor máximo
PPM_WHITESPACE = b" \t\r\n"


# ---------------------------------------------------------------- Bitmap


@dataclass(frozen=True)
class Bitmap:
    """Imagem RGBA imutável (`data` tem 4 bytes por pixel, linha a linha).

        Bitmap.from_rows([[(255, 0, 0), (0, 0, 255, 128)]]).resize(4, 2)
    """

    width: int
    height: int
    data: bytes

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError(f"Bitmap: dimensões precisam ser > 0 (recebi {self.width}x{self.height})")
        if self.width * self.height > MAX_PIXELS:
            raise ValueError(f"Bitmap: imagem grande demais ({self.width}x{self.height}, máximo {MAX_PIXELS} pixels)")
        if len(self.data) != self.width * self.height * RGBA:
            raise ValueError(f"Bitmap: esperava {self.width * self.height * RGBA} bytes RGBA, recebi {len(self.data)}")

    @classmethod
    def from_rows(cls, rows: Sequence[Sequence[Sequence[int]]]) -> Bitmap:
        """Linhas de pixels (r, g, b) ou (r, g, b, a), de 0 a 255."""
        widths = {len(r) for r in rows}
        if len(widths) != 1:
            raise ValueError("Bitmap.from_rows: todas as linhas precisam ter o mesmo tamanho")
        out = bytearray()
        for row in rows:
            for px in row:
                if len(px) not in (RGBA - 1, RGBA) or not all(0 <= v <= CHANNEL_MAX for v in px):
                    raise ValueError(f"Bitmap.from_rows: pixel inválido {px!r} (use (r, g, b) ou (r, g, b, a), 0-255)")
                out += bytes(px) if len(px) == RGBA else bytes((*px, OPAQUE))
        return cls(widths.pop(), len(rows), bytes(out))

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        i = (y * self.width + x) * RGBA
        return tuple(self.data[i : i + RGBA])  # type: ignore[return-value]

    def resize(self, width: int, height: int, *, method: str = "nearest") -> Bitmap:
        """Novo Bitmap redimensionado: "nearest" (vizinho mais próximo) ou "box" (média da área)."""
        if method not in RESIZE_METHODS:
            raise ValueError(f"Bitmap.resize: método precisa ser um de {', '.join(RESIZE_METHODS)} (recebi {method!r})")
        if (width, height) == (self.width, self.height):
            return self
        return _resize(self, width, height, method)


@lru_cache(maxsize=32)
def _resize(bmp: Bitmap, width: int, height: int, method: str) -> Bitmap:
    if width <= 0 or height <= 0:
        raise ValueError(f"Bitmap.resize: dimensões precisam ser > 0 (recebi {width}x{height})")
    if method == "nearest":
        xs = [(x * bmp.width // width) * RGBA for x in range(width)]
        rows = []
        for y in range(height):
            base = (y * bmp.height // height) * bmp.width * RGBA
            rows.append(b"".join(bmp.data[base + i : base + i + RGBA] for i in xs))
        return Bitmap(width, height, b"".join(rows))
    out = bytearray()
    for y in range(height):
        y0, y1 = _span(y, bmp.height, height)
        for x in range(width):
            out += _box_average(bmp, _span(x, bmp.width, width), (y0, y1))
    return Bitmap(width, height, bytes(out))


def _span(i: int, src: int, dst: int) -> tuple[int, int]:
    start = i * src // dst
    return start, max(start + 1, (i + 1) * src // dst)


def _box_average(bmp: Bitmap, xs: tuple[int, int], ys: tuple[int, int]) -> bytes:
    sums = [0] * RGBA
    for y in range(*ys):
        row = y * bmp.width * RGBA
        for x in range(*xs):
            i = row + x * RGBA
            for c in range(RGBA):
                sums[c] += bmp.data[i + c]
    count = (xs[1] - xs[0]) * (ys[1] - ys[0])
    return bytes(round(s / count) for s in sums)


# ---------------------------------------------------------------- PNG


def _chunks(data: bytes):
    """(tipo, conteúdo) de cada chunk até o IEND, conferindo tamanhos e CRC."""
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("PNG inválido: assinatura ausente")
    pos = len(PNG_SIGNATURE)
    while pos + CHUNK_HEAD.size <= len(data):
        length, kind = CHUNK_HEAD.unpack_from(data, pos)
        start = pos + CHUNK_HEAD.size
        end = start + length
        if end + CRC.size > len(data):
            raise ValueError(f"PNG inválido: chunk {kind!r} declara {length} bytes além do fim do arquivo")
        body = data[start:end]
        if zlib.crc32(kind + body) != CRC.unpack_from(data, end)[0]:
            raise ValueError(f"PNG corrompido: CRC errado no chunk {kind!r}")
        yield kind, body
        if kind == b"IEND":
            return
        pos = end + CRC.size
    raise ValueError("PNG truncado: falta o chunk IEND")


def _header(body: bytes) -> tuple[int, int, int]:
    """(largura, altura, tipo de cor) depois de validar o IHDR."""
    if len(body) != IHDR_FORMAT.size:
        raise ValueError("PNG inválido: IHDR com tamanho errado")
    width, height, depth, color_type, compression, filtering, interlace = IHDR_FORMAT.unpack(body)
    if width == 0 or height == 0:
        raise ValueError("PNG inválido: dimensões zeradas")
    if width * height > MAX_PIXELS:
        raise ValueError(f"PNG grande demais: {width}x{height} (máximo {MAX_PIXELS} pixels)")
    if color_type not in PNG_CHANNELS:
        raise ValueError(f"PNG: tipo de cor {color_type} não suportado")
    if depth != PNG_DEPTH:
        raise ValueError(f"PNG: profundidade de {depth} bits não suportada (só 8 bits)")
    if interlace:
        raise ValueError("PNG: imagens entrelaçadas (Adam7) não são suportadas")
    if compression or filtering:
        raise ValueError("PNG inválido: método de compressão ou filtro desconhecido")
    return width, height, color_type


def _inflate(compressed: bytes, expected: int) -> bytes:
    inflater = zlib.decompressobj()
    try:
        raw = inflater.decompress(compressed, expected + 1)  # nunca descomprime além do esperado
    except zlib.error as e:
        raise ValueError(f"PNG corrompido: dados zlib inválidos ({e})") from None
    if len(raw) != expected:
        raise ValueError(f"PNG inválido: tamanho dos dados {len(raw)} bytes, esperava {expected}")
    return raw


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter_line(kind: int, line: bytearray, prior: bytes, bpp: int) -> None:
    """Desfaz o filtro de uma linha no lugar (a linha é um bytearray novo, local ao decodificador)."""
    n = len(line)
    if kind == 1:
        for i in range(bpp, n):
            line[i] = (line[i] + line[i - bpp]) & 0xFF
    elif kind == 2:
        for i in range(n):
            line[i] = (line[i] + prior[i]) & 0xFF
    elif kind == 3:
        for i in range(n):
            left = line[i - bpp] if i >= bpp else 0
            line[i] = (line[i] + ((left + prior[i]) >> 1)) & 0xFF
    elif kind == 4:
        for i in range(n):
            left, up_left = (line[i - bpp], prior[i - bpp]) if i >= bpp else (0, 0)
            line[i] = (line[i] + _paeth(left, prior[i], up_left)) & 0xFF


def _unfilter(raw: bytes, width: int, height: int, bpp: int) -> bytes:
    stride = width * bpp
    prior = bytes(stride)
    out = []
    for y in range(height):
        start = y * (stride + 1)
        kind = raw[start]
        if kind >= FILTER_COUNT:
            raise ValueError(f"PNG inválido: tipo de filtro {kind} na linha {y}")
        line = bytearray(raw[start + 1 : start + 1 + stride])
        _unfilter_line(kind, line, prior, bpp)
        prior = bytes(line)
        out.append(prior)
    return b"".join(out)


def _palette_rgba(pixels: bytes, palette: bytes, alpha: bytes) -> bytes:
    if not palette:
        raise ValueError("PNG inválido: imagem com paleta sem chunk PLTE")
    if len(palette) % PALETTE_ENTRY:
        raise ValueError("PNG inválido: PLTE com tamanho que não é múltiplo de 3")
    count = len(palette) // PALETTE_ENTRY
    if max(pixels) >= count:
        raise ValueError(f"PNG inválido: índice {max(pixels)} fora da paleta de {count} cores")
    table = [palette[i * 3 : i * 3 + 3] + bytes((alpha[i] if i < len(alpha) else OPAQUE,)) for i in range(count)]
    return b"".join(table[i] for i in pixels)


def _to_rgba(pixels: bytes, color_type: int, palette: bytes, alpha: bytes) -> bytes:
    if color_type == 6:
        return pixels
    if color_type == 3:
        return _palette_rgba(pixels, palette, alpha)
    bpp = PNG_CHANNELS[color_type]
    n = len(pixels) // bpp
    out = bytearray(n * RGBA)
    if color_type == 2:
        out[0::4], out[1::4], out[2::4] = pixels[0::3], pixels[1::3], pixels[2::3]
        out[3::4] = bytes((OPAQUE,)) * n
        return bytes(out)
    gray = pixels[0::bpp]
    out[0::4] = out[1::4] = out[2::4] = gray
    out[3::4] = pixels[1::2] if color_type == 4 else bytes((OPAQUE,)) * n
    return bytes(out)


def decode_png(data: bytes) -> Bitmap:
    """Decodifica um PNG de 8 bits (tipos de cor 0, 2, 3, 4 e 6, sem entrelaçamento)."""
    header = None
    palette = alpha = b""
    idat = []
    for kind, body in _chunks(data):
        if header is None and kind != b"IHDR":
            raise ValueError("PNG inválido: o primeiro chunk precisa ser IHDR")
        if kind == b"IHDR":
            header = _header(body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            alpha = body
        elif kind == b"IDAT":
            idat.append(body)
    if not idat:
        raise ValueError("PNG inválido: nenhum chunk IDAT")
    width, height, color_type = header  # type: ignore[misc]
    bpp = PNG_CHANNELS[color_type]
    raw = _inflate(b"".join(idat), height * (width * bpp + 1))
    return Bitmap(width, height, _to_rgba(_unfilter(raw, width, height, bpp), color_type, palette, alpha))


# ---------------------------------------------------------------- PPM


def _ppm_fields(data: bytes, count: int, pos: int) -> tuple[list[int], int]:
    """`count` números do cabeçalho a partir de `pos`, pulando espaços e comentários (#)."""
    values = []
    while len(values) < count:
        while pos < len(data) and data[pos] in PPM_WHITESPACE:
            pos += 1
        if data[pos : pos + 1] == b"#":
            pos = data.find(b"\n", pos)
            pos = len(data) if pos < 0 else pos
            continue
        start = pos
        while pos < len(data) and data[pos : pos + 1].isdigit():
            pos += 1
        if start == pos:
            raise ValueError("PPM inválido: cabeçalho incompleto")
        values.append(int(data[start:pos]))
    return values, pos


def decode_ppm(data: bytes) -> Bitmap:
    """Decodifica PPM binário (P6) ou texto (P3) com até 8 bits por canal."""
    magic = data[:2]
    if magic not in PPM_MAGICS:
        raise ValueError("PPM: só os formatos P6 e P3 são suportados")
    (width, height, maxval), pos = _ppm_fields(data, PPM_HEADER_FIELDS, 2)
    if not 0 < maxval <= CHANNEL_MAX:
        raise ValueError(f"PPM: valor máximo {maxval} não suportado (só 8 bits, até 255)")
    if width * height > MAX_PIXELS or width <= 0 or height <= 0:
        raise ValueError(f"PPM: dimensões inválidas ou grandes demais ({width}x{height})")
    size = width * height * 3
    if magic == b"P6":
        samples = data[pos + 1 : pos + 1 + size]
    else:
        samples = bytes(min(int(v), maxval) for v in data[pos:].split()[:size])
    if len(samples) != size:
        raise ValueError(f"PPM inválido: tamanho dos dados {len(samples)}, esperava {size}")
    if maxval != CHANNEL_MAX:
        samples = bytes(v * CHANNEL_MAX // maxval for v in samples)
    return Bitmap(width, height, _to_rgba(samples, 2, b"", b""))


# ---------------------------------------------------------------- carregamento com cache

Source = Union[str, os.PathLike, bytes, Bitmap]


@lru_cache(maxsize=16)
def _decode_bytes(data: bytes) -> Bitmap:
    if data.startswith(PNG_SIGNATURE):
        return decode_png(data)
    if data[:2] in PPM_MAGICS:
        return decode_ppm(data)
    raise ValueError("formato desconhecido (use PNG ou PPM)")


@lru_cache(maxsize=16)
def _load_path(path: str, mtime_ns: int, size: int) -> Bitmap | str:
    """Bitmap do arquivo, ou a mensagem de erro (erros também ficam no cache até o arquivo mudar)."""
    if size > MAX_FILE_BYTES:
        return f"{path}: arquivo grande demais ({size} bytes)"
    try:
        with open(path, "rb") as f:
            return _decode_bytes(f.read())
    except OSError as e:
        return f"{path}: {e.strerror or e}"
    except ValueError as e:
        return f"{path}: {e}"


def load_bitmap(source: Source) -> Bitmap | str:
    """Bitmap de um caminho, bytes ou Bitmap; em caso de erro devolve a mensagem (não levanta)."""
    if isinstance(source, Bitmap):
        return source
    if isinstance(source, (bytes, bytearray)):
        try:
            return _decode_bytes(bytes(source))
        except ValueError as e:
            return str(e)
    path = os.fspath(source)
    try:
        st = os.stat(path)
    except OSError as e:
        return f"{path}: {e.strerror or e}"
    return _load_path(path, st.st_mtime_ns, st.st_size)


# ---------------------------------------------------------------- Image


def fit_size(width: int, height: int, max_w: int, max_h: int) -> tuple[int, int]:
    """Tamanho que cabe em max_w x max_h mantendo a proporção, sem ampliar."""
    scale = min(1.0, max_w / width, max_h / height)
    return max(1, math.floor(width * scale)), max(1, math.floor(height * scale))


def _blend(px: tuple[int, ...], bg: tuple[int, int, int]) -> str:
    a = px[3]
    r, g, b = (round(bg[i] + (px[i] - bg[i]) * a / CHANNEL_MAX) for i in range(3))
    return f"#{r:02x}{g:02x}{b:02x}"


CellRows = tuple[tuple[tuple[str, CellStyle], ...], ...]  # linhas de (caractere, estilo) prontas para desenhar


@lru_cache(maxsize=16)
def _image_cells(bmp: Bitmap, cols: int, rows: int, bg: str, mode: str) -> CellRows:
    """Células (caractere, estilo) da imagem ajustada; `mode` entra na chave porque muda os códigos SGR."""
    w, h = fit_size(bmp.width, bmp.height, cols, rows * HALVES)
    small = bmp.resize(w, h, method="box" if w < bmp.width else "nearest")
    back = _rgb(bg)
    out = []
    for r in range((h + 1) // HALVES):
        line = []
        for c in range(w):
            top = _blend(small.pixel(c, r * HALVES), back)
            bottom = _blend(small.pixel(c, r * HALVES + 1), back) if r * HALVES + 1 < h else None
            ch, fg, bgc = half_block(top, bottom)  # type: ignore[misc]
            line.append((ch, cell_style(fg, bgc, 0)))
        out.append(tuple(line))
    return tuple(out)


class Image(Node):
    """Imagem PNG/PPM em meio-bloco (dois pixels por célula), cabendo no espaço sem distorcer.

        Image("foto.png")                     # também aceita bytes ou um Bitmap
    """

    __slots__ = ("protocol", "source")

    def __init__(self, source: Source, *, protocol: str = "auto", **layout) -> None:
        super().__init__(**layout)
        if protocol not in PROTOCOLS:
            raise ValueError(f"Image: protocol precisa ser um de {', '.join(PROTOCOLS)} (recebi {protocol!r})")
        self.source, self.protocol = source, protocol

    def _error(self, message: str) -> Text:
        return Text(f"imagem: {message}", style="$error")

    def _measure(self, max_w: int) -> tuple[int, int]:
        bmp = load_bitmap(self.source)
        if isinstance(bmp, str):
            return self._error(bmp).measure(max_w)
        w, h = fit_size(bmp.width, bmp.height, max_w, math.inf)
        return w, (h + 1) // HALVES

    def _render(self, buf: Buffer, rect: Rect) -> None:
        bmp = load_bitmap(self.source)
        if isinstance(bmp, str):
            self._error(bmp).render(buf, rect)
            return
        cells = _image_cells(bmp, rect.w, rect.h, current_theme().bg, color_mode())
        for r, line in enumerate(cells):
            for c, (ch, cs) in enumerate(line):
                buf.put(rect.x + c, rect.y + r, ch, cs, rect)


def kitty_escape(png_bytes: bytes, cols: int, rows: int) -> str:
    """Sequência APC do protocolo gráfico do kitty que mostra um PNG em cols x rows células.

    O base64 vai em pedaços de 4096 bytes (m=1 em todos menos no último); q=2 silencia as respostas.
    """
    if cols <= 0 or rows <= 0:
        raise ValueError(f"kitty_escape: colunas e linhas precisam ser > 0 (recebi {cols}, {rows})")
    payload = base64.standard_b64encode(png_bytes).decode("ascii")
    pieces = [payload[i : i + KITTY_CHUNK] for i in range(0, len(payload), KITTY_CHUNK)] or [""]
    out = []
    for i, piece in enumerate(pieces):
        more = int(i < len(pieces) - 1)
        keys = f"a=T,f=100,c={cols},r={rows},q=2,m={more}" if i == 0 else f"m={more}"
        out.append(f"\x1b_G{keys};{piece}\x1b\\")
    return "".join(out)


# ---------------------------------------------------------------- Pixels

TRANSPARENT = " "


def _pixel_grid(art: str | Sequence[Sequence[Color]], colors: Mapping[str, Color] | None):
    if not isinstance(art, str):
        return tuple(tuple(row) for row in art)
    palette = dict(colors or {})
    grid = []
    for line in art.split("\n"):
        row = []
        for ch in line:
            if ch != TRANSPARENT and ch not in palette:
                raise ValueError(f"Pixels: caractere {ch!r} sem cor no mapeamento (espaço é transparente)")
            row.append(palette.get(ch))
        grid.append(tuple(row))
    return tuple(grid)


class Pixels(Node):
    """Pixel art em meio-bloco: grade de cores (None é transparente) ou texto + mapa caractere -> cor.

        Pixels("#.#\\n.#.", {"#": "$primary", ".": None})
    """

    __slots__ = ("grid",)

    def __init__(self, art: str | Sequence[Sequence[Color]], colors: Mapping[str, Color] | None = None,
                 **layout) -> None:
        super().__init__(**layout)
        self.grid = _pixel_grid(art, colors)
        for row in self.grid:
            for color in row:
                check_color(color)

    def _measure(self, max_w: int) -> tuple[int, int]:
        width = max((len(r) for r in self.grid), default=0)
        return min(width, max_w), (len(self.grid) + 1) // HALVES

    def _color(self, x: int, y: int) -> Color:
        row = self.grid[y] if y < len(self.grid) else ()
        return row[x] if x < len(row) else None

    def _render(self, buf: Buffer, rect: Rect) -> None:
        width = max((len(r) for r in self.grid), default=0)
        for r in range((len(self.grid) + 1) // HALVES):
            for c in range(width):
                cell = half_block(self._color(c, r * HALVES), self._color(c, r * HALVES + 1))
                if cell is not None:
                    ch, fg, bg = cell
                    buf.put(rect.x + c, rect.y + r, ch, cell_style(fg, bg, 0), rect)
