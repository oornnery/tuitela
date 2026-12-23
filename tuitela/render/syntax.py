"""Simple syntax highlighting, with no dependencies, using the theme colors.

    highlight_line('def hello(): return "hi"', "python")   # [(span, Style), ...]
    Code(source, language="python", line_numbers=True, highlight_lines={3})

Works line by line (regex), so it tolerates incomplete code while typing.
shortcut: multiline strings and comments (\"\"\"...\"\"\", /* ... */) are only colored
on the line where they open and close; swap for a stateful lexer if this gets in the way.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

from ..core.keys import Copies
from .buffer import Buffer
from .node import Node, Rect
from .options import CodeMark
from .style import EMPTY, Style, StyleLike, as_style
from .text import str_width

COPY_ICON = "⧉"
COPY_ROOM = 3  # columns kept for the copy button: some fonts draw the icon wider than one cell
MARKS: dict[str, tuple[str, str]] = {  # the glyph and color of each gutter mark
    "error": ("●", "$error"),
    "warning": ("▲", "$warning"),
    "added": ("+", "$success"),
    "removed": ("-", "$error"),
}
MARK_GUTTER = 2  # the gutter of marks without line numbers: the mark and a space

STYLES = {
    "comment": Style(fg="$muted", italic=True),
    "string": Style(fg="$success"),
    "number": Style(fg="$warning"),
    "keyword": Style(fg="$secondary", bold=True),
    "builtin": Style(fg="$warning"),
    "func": Style(fg="$primary"),
    "decorator": Style(fg="$warning"),
    "constant": Style(fg="$warning", bold=True),
    "directive": Style(fg="$secondary"),
}


@dataclass(frozen=True)
class Language:
    keywords: frozenset[str]
    builtins: frozenset[str] = frozenset()
    constants: frozenset[str] = frozenset()
    comment: str = "#"
    decorators: bool = False
    directives: bool = False  # preprocessor lines: #include, #define...
    headers: bool = False  # a start line, `Name: value` headers and a `name=value` body, instead of code


def _words(s: str) -> frozenset[str]:
    return frozenset(s.split())


LANGUAGES: dict[str, Language] = {
    "python": Language(
        _words("and as assert async await break class continue def del elif else except finally for from global "
               "if import in is lambda match case nonlocal not or pass raise return try while with yield"),
        _words("print len range str int float bool list dict set tuple type isinstance super open enumerate "
               "zip map filter sorted min max sum any all repr self cls"),
        _words("True False None"),
        decorators=True,
    ),
    "javascript": Language(
        _words("const let var function return if else for while do break continue switch case default new "
               "class extends import export from async await try catch finally throw typeof instanceof of in "
               "interface type enum implements yield delete void"),
        _words("console Math JSON Promise Array Object String Number Boolean Map Set this"),
        _words("true false null undefined NaN"),
        decorators=True,
        comment="//",
    ),
    "rust": Language(
        _words("fn let mut pub struct enum impl trait for in while loop if else match return use mod crate self "
               "super as where async await move ref dyn const static unsafe type break continue"),
        _words("String Vec Option Result Box Some None Ok Err println format vec i32 i64 u8 u32 u64 usize f64 "
               "bool str Self"),
        _words("true false"),
        comment="//",
    ),
    "go": Language(
        _words("func package import var const type struct interface map chan go defer return if else for range "
               "switch case default break continue select fallthrough"),
        _words("string int int64 float64 bool byte rune error make new len cap append panic fmt"),
        _words("true false nil iota"),
        comment="//",
    ),
    "c": Language(
        _words("auto break case const continue default do else enum extern for goto if inline register restrict "
               "return sizeof static struct switch typedef union volatile while"),
        _words("char double float int long short signed unsigned void size_t bool FILE printf scanf malloc free "
               "int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t"),
        _words("NULL true false EOF stdin stdout stderr"),
        comment="//",
        directives=True,
    ),
    "cpp": Language(
        _words("alignas auto break case catch class const constexpr continue default delete do else enum explicit "
               "export extern for friend goto if inline namespace new noexcept operator private protected public "
               "return sizeof static struct switch template this throw try typedef typename union using virtual "
               "volatile while override final concept requires co_await co_return co_yield"),
        _words("bool char double float int long short signed unsigned void size_t std string vector map set "
               "unique_ptr shared_ptr cout cin cerr endl"),
        _words("nullptr true false NULL"),
        comment="//",
        directives=True,
    ),
    "java": Language(
        _words("abstract assert break case catch class const continue default do else enum extends final finally "
               "for if implements import instanceof interface native new package private protected public return "
               "static super switch synchronized this throw throws try void volatile while var record"),
        _words("boolean byte char double float int long short String Integer Long Double Object List Map Set System"),
        _words("true false null"),
        decorators=True,
        comment="//",
    ),
    "sql": Language(
        _words("select from where and or not in is null as join left right inner outer on group by order having "
               "limit offset insert into values update set delete create table alter drop index primary key "
               "foreign references unique default distinct union all case when then else end with "
               "SELECT FROM WHERE AND OR NOT IN IS NULL AS JOIN LEFT RIGHT INNER OUTER ON GROUP BY ORDER HAVING "
               "LIMIT OFFSET INSERT INTO VALUES UPDATE SET DELETE CREATE TABLE ALTER DROP INDEX PRIMARY KEY "
               "FOREIGN REFERENCES UNIQUE DEFAULT DISTINCT UNION ALL CASE WHEN THEN ELSE END WITH"),
        _words("count sum avg min max coalesce now COUNT SUM AVG MIN MAX COALESCE NOW "
               "int integer text varchar boolean timestamp date INT INTEGER TEXT VARCHAR BOOLEAN TIMESTAMP DATE"),
        _words("true false TRUE FALSE"),
        comment="--",
    ),
    "yaml": Language(frozenset(), constants=_words("true false null yes no on off")),
    "bash": Language(
        _words("if then else elif fi for while do done case esac function in return export local echo cd"),
        _words("ls cat grep sed awk uv git python"),
        _words("true false"),
    ),
    "json": Language(frozenset(), constants=_words("true false null")),
    "toml": Language(frozenset(), constants=_words("true false")),
    "http": Language(frozenset(), headers=True),
}
_ALIASES = {"py": "python", "js": "javascript", "ts": "javascript", "typescript": "javascript", "rs": "rust",
            "golang": "go", "sh": "bash", "shell": "bash", "zsh": "bash", "h": "c", "c++": "cpp", "cc": "cpp",
            "cxx": "cpp", "hpp": "cpp", "hh": "cpp", "yml": "yaml", "postgres": "sql", "sqlite": "sql", "mysql": "sql",
            "sip": "http"}
_MESSAGE = re.compile("|".join((  # HTTP and SIP messages; the groups are names of STYLES
    r"(?P<keyword>^[A-Z]+(?=\s+\S+\s+(?:HTTP|SIP)/\d))",  # the method
    r"(?P<directive>\b(?:HTTP|SIP)/\d(?:\.\d)?(?:/[A-Z]+)?)",  # the version, with the transport in a Via
    r"(?P<func>^[\w-]+(?=[:=]))",  # the name of a header, or of a line of the body
    r"(?P<string><[^>]*>?|\"[^\"]*\"?|\b(?:sips?:|https?://)[^\s;,]+)",
    r"(?P<number>\b\d+(?:\.\d+)*\b)")))


def language(name: str | None) -> Language | None:
    if not name:
        return None
    name = name.lower()
    return LANGUAGES.get(_ALIASES.get(name, name))


@lru_cache(maxsize=16)
def _pattern(lang: Language) -> re.Pattern:
    if lang.headers:
        return _MESSAGE
    comment = re.escape(lang.comment)
    parts = [
        rf"(?P<comment>{comment}.*$)",
        r"(?P<string>\"\"\".*?\"\"\"|'''.*?'''|\"(?:\\.|[^\"\\])*\"?|'(?:\\.|[^'\\])*'?|`[^`]*`?)",
        r"(?P<number>\b(?:0x[0-9a-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:e[+-]?\d+)?)\b)",
    ]
    if lang.directives:
        parts.insert(0, r"(?P<directive>^\s*#\s*\w+)")
    if lang.decorators:
        parts.append(r"(?P<decorator>@[\w.]+)")
    parts += [r"(?P<func>\b[A-Za-z_]\w*(?=\s*\())", r"(?P<word>\b[A-Za-z_]\w*\b)"]
    return re.compile("|".join(parts))


def _kind(lang: Language, group: str | None, text: str) -> str | None:
    """The style name of a token: a word is a keyword, a builtin, a constant or plain text (None); a name
    before `(` that is a keyword stays a keyword."""
    if group == "word":
        return ("keyword" if text in lang.keywords else "builtin" if text in lang.builtins
                else "constant" if text in lang.constants else None)
    return "keyword" if group == "func" and text in lang.keywords else group


@lru_cache(maxsize=4096)
def highlight_line(line: str, lang_name: str | None) -> tuple[tuple[str, Style], ...]:
    """(text, style) spans of a line. Unknown language: the line without style."""
    lang = language(lang_name)
    if lang is None or not line:
        return ((line, EMPTY),) if line else ()
    out: list[tuple[str, Style]] = []
    pos = 0
    for m in _pattern(lang).finditer(line):
        text = m.group()
        kind = _kind(lang, m.lastgroup, text)
        if kind is None:
            continue
        if m.start() > pos:
            out.append((line[pos : m.start()], EMPTY))
        out.append((text, STYLES[kind]))
        pos = m.end()
    if pos < len(line):
        out.append((line[pos:], EMPTY))
    return tuple(out)


def put_spans(buf: Buffer, x: int, y: int, spans, base: Style, skip: int, width: int, clip: Rect) -> None:
    """Draw spans skipping `skip` characters and stopping at `width` columns."""
    used = 0
    for text, st in spans:
        if skip >= len(text):
            skip -= len(text)
            continue
        text, skip = text[skip:], 0
        room = width - used
        if room <= 0:
            return
        text = text[:room]
        buf.put(x + used, y, text, (base | st).cell, clip)
        used += str_width(text)


class Code(Node):
    """Read-only code block, with highlighting, line numbers and marked lines.
    `copy=True` adds a copy button at the top right: a click copies the code (no handler needed).
    `marks={12: "error"}` puts a colored mark in the gutter of a line: "error", "warning", "added" or "removed".
    """

    inert = True
    __slots__ = ("_widest", "copy", "highlight_lines", "language", "line_numbers", "lines", "marks", "source",
                 "start")

    def __init__(self, source: str, language: str | None = "python", *, line_numbers: bool = True,
                 highlight_lines: set[int] | frozenset[int] = frozenset(), start: int = 1, copy: bool = False,
                 marks: Mapping[int, CodeMark] | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        marks = marks or {}
        if wrong := [kind for kind in marks.values() if kind not in MARKS]:
            raise ValueError(f"Code: unknown mark {wrong[0]!r} (options: {', '.join(MARKS)})")
        self.marks = {line: (MARKS[kind][0], as_style(MARKS[kind][1]).cell) for line, kind in marks.items()}
        self.source = source.rstrip("\n")
        self.copy = copy
        self.lines = source.expandtabs(4).rstrip("\n").split("\n")
        self.language = language
        self.line_numbers = line_numbers
        self.highlight_lines = highlight_lines
        self.start = start
        self._widest: int | None = None  # columns of the widest line, once measured

    def _gutter(self) -> int:
        if self.line_numbers:
            return len(str(self.start + len(self.lines) - 1)) + 2
        return MARK_GUTTER if self.marks else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        if self._widest is None:
            self._widest = max((str_width(line) for line in self.lines), default=0)
        return self._widest + self._gutter(), len(self.lines)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        gutter = self._gutter()
        num_style = as_style("$muted") | self.style
        # only the lines inside the buffer: long code in a Viewport is laid out whole but drawn by window
        for i in range(max(0, -rect.y), min(rect.h, len(self.lines), buf.h - rect.y)):
            line = self.lines[i]
            y = rect.y + i
            n = self.start + i
            base = self.style
            if n in self.highlight_lines:
                base = base | Style(bg="$surface")
                buf.fill(Rect(rect.x, y, rect.w, 1), " ", base.cell)
            if self.line_numbers:
                mark = "▌" if n in self.highlight_lines else " "
                buf.put(rect.x, y, f"{n:>{gutter - 2}}{mark}", num_style.cell, rect)
            if n in self.marks:
                buf.put(rect.x + gutter - 2, y, self.marks[n][0], self.marks[n][1], rect)
            put_spans(buf, rect.x + gutter, y, highlight_line(line, self.language), base, 0, rect.w - gutter, rect)
        if self.copy and rect.w >= COPY_ROOM * 2 and rect.h > 0:
            x = rect.x + rect.w - COPY_ROOM
            buf.put(x, rect.y, COPY_ICON, (self.style | as_style("$muted")).cell, rect)
            buf.regions.append((Copies(self.source, "code copied"), Rect(x - 1, rect.y, COPY_ROOM + 1, 1)))
