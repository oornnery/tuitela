"""Fuzzy finder: type to filter a long list, see ranked results with the matched letters and a preview.

    files: FinderState = FinderState(paths)                     # in the model; items: str or (text, value)
    Finder(m.files, on_pick=open_file, preview=show)            # open_file(m, path); show(path) -> a node

    return m, find(paths, on_pick=open_file, preview=show)      # the same in a modal
    return m, find([("Open", "open", "ctrl+o"), ("Quit", "quit", "q")], title="Commands", on_pick=run)
                                                                # a command palette: (text, value, note)
    return m, find([ListGroup("File"), *file_commands, ListGroup("View"), *view_commands], on_pick=run)
                                                                # under headers, until something is typed

Matching is a subsequence match (the letters of the query in order, ignoring case). Consecutive letters, letters at
the start of a word or of a path segment and shorter texts rank higher; an empty query keeps the original order.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Hashable, Sequence
from dataclasses import field
from functools import lru_cache
from typing import Any

from ...core.effects import Pop, Push, answer, dialog
from ...core.keys import Click, Key, Paste, Scroll, is_wheel
from ...core.state import Field, Model, clamp
from ...layout.box import Panel
from ...layout.overlay import BACKDROP, Modal
from ...layout.stack import Align
from ...render.buffer import Buffer
from ...render.geometry import Rect, first_shown
from ...render.node import UNSET, Child, Text, Widget
from ...render.style import Style, StyleLike, as_style
from ...render.text import str_width, truncate
from ..common import GROUP_STYLE, ListGroup
from ..frame.footer import Help
from ..input.field import Input

# ---------------------------------------------------------------- scoring

MATCH = 16  # each matched letter
CONSECUTIVE = 12  # a letter right after the previous match
SEGMENT_START = 14  # a letter at the start of the text or right after "/"
WORD_START = 10  # a letter after a space, "_", "-" or ".", or an uppercase one after a lowercase one
MAX_GAP_PENALTY = 8  # skipped letters cost one point each, up to this much per gap
LENGTH_STEP = 8  # one point less for every this many characters of text (shorter texts win ties)
SEGMENT_SEPARATORS = frozenset("/\\")
WORD_SEPARATORS = frozenset(" _-.:")

# ---------------------------------------------------------------- state

PAGE = 10
CACHE_SIZE = 16  # queries whose results are kept (backspace and retyping are instant)
MOVES = {"up": -1, "ctrl+p": -1, "down": 1, "ctrl+n": 1, "pgup": -PAGE, "pgdn": PAGE}
PICK_KEYS = ("enter",)

# ---------------------------------------------------------------- widget

DEFAULT_ROWS = 12
PREVIEW_RATIO = 0.5  # share of the width (or height, stacked) given to the preview
PROMPT = "› "
BOX_ROWS = 3  # rows the boxed look adds: the two borders of the list and the rule under the query
MARKER = "›"
MARKED = Style(bg="$surface", bold=True)
HIT = Style(fg="$primary", bold=True)
NOTE = Style(fg="$muted")
NOTE_GAP = 2  # columns between a row's text and its note
FINDER_DIALOG_WIDTH = 96
FINDER_DIALOG_PLAIN_WIDTH = 64
FINDER_DIALOG_ROWS = 16


def _boundary(text: str, i: int) -> int:
    """Bonus for a match at position i: start of a path segment, start of a word or none."""
    if i == 0 or text[i - 1] in SEGMENT_SEPARATORS:
        return SEGMENT_START
    prev = text[i - 1]
    if prev in WORD_SEPARATORS or (prev.islower() and text[i].isupper()):
        return WORD_START
    return 0


@lru_cache(maxsize=1)  # one query is matched against every text
def _inside(q: str) -> int:
    """The bonus of the pieces after the first ("widget.py" has two), which scattered letters get one by one."""
    return sum(_boundary(q, i) for i in range(1, len(q)))


def _contiguous(q: str, low: str, text: str) -> tuple[int, Sequence[int]] | None:
    """The query as one piece: the last occurrence (a file name beats its folders) or the first, if it starts a word."""
    last = low.rfind(q)
    if last < 0:
        return None
    first = low.find(q)
    bonus = _boundary(text, last)
    if first != last and (first_bonus := _boundary(text, first)) > bonus:
        last, bonus = first, first_bonus
    return len(q) * MATCH + (len(q) - 1) * CONSECUTIVE + bonus + _inside(q), range(last, last + len(q))


def _scattered(q: str, low: str, text: str) -> tuple[int, Sequence[int]] | None:
    """The letters of the query in order, each at its first place after the previous one."""
    positions: list[int] = []
    score, pos, prev = 0, 0, -2
    for ch in q:
        at = low.find(ch, pos)
        if at < 0:
            return None
        score += MATCH + _boundary(text, at)
        score += CONSECUTIVE if at == prev + 1 else -min(at - pos, MAX_GAP_PENALTY)
        positions.append(at)
        prev, pos = at, at + 1
    return score, positions


def fuzzy_match(query: str, text: str, lowered: str | None = None) -> tuple[int, Sequence[int]] | None:
    """(score, matched positions) of `text` for `query` (higher is better), or None if it does not match.

        fuzzy_match("fnd", "tuitela/widgets/finder.py")      # (score, [16, 18, 19])
    """
    if not query:
        return 0, ()
    return _match(query.lower(), lowered if lowered is not None else text.lower(), text)


def _match(q: str, low: str, text: str) -> tuple[int, Sequence[int]] | None:
    found = _contiguous(q, low, text) or _scattered(q, low, text)
    if found is None:
        return None
    return found[0] - len(text) // LENGTH_STEP, found[1]


def _subsequence(q: str) -> re.Pattern[str]:
    """Regex that finds the letters of `q` in order (a C-speed filter before scoring in Python)."""
    parts = [re.escape(q[0])] + [f"[^{re.escape(ch)}]*{re.escape(ch)}" for ch in q[1:]]
    return re.compile("".join(parts), re.DOTALL)


def rank(query: str, texts: Sequence[str], lowered: Sequence[str], candidates: Sequence[int]) -> tuple[int, ...]:
    """Indices of the `candidates` that match `query`, best first (ties: shorter text, then original order)."""
    if not query:
        return tuple(candidates)
    q = query.lower()
    search = _subsequence(q).search
    scored = []
    for i in candidates:
        low = lowered[i]
        if search(low) is None:
            continue
        found = _match(q, low, texts[i])
        if found is not None:
            scored.append((-found[0], len(low), i))
    scored.sort()
    return tuple(i for _, _, i in scored)


# ---------------------------------------------------------------- state


def fuzzy_filter(query: str, items: Sequence[Any]) -> list[Any]:
    """The items whose text has the letters of `query` in order, best match first (ties: the shorter text, then
    their order). An item is a str or a tuple whose first element is its text (`(name, description)`).

        fuzzy_filter("wq", [("write", "..."), ("write-quit", "...")])     # [("write-quit", "...")]
    """
    texts = [_text_of(item) for item in items]
    return [items[i] for i in rank(query, texts, [t.lower() for t in texts], range(len(items)))]


def _text_of(item: Any) -> str:
    return item if isinstance(item, str) else str(item[0])


def _value_of(item: Any) -> Any:
    return item if isinstance(item, str) else item[1]


def _note_of(item: Any) -> str:
    return "" if isinstance(item, str) or len(item) < 3 else str(item[2])


def _grouped(items: Sequence[Any]) -> tuple[tuple, tuple[tuple[int, str], ...]]:
    """The items without their `ListGroup` headers, and each header with the index of the item it comes before."""
    kept: list[Any] = []
    groups: list[tuple[int, str]] = []
    for item in items:
        if isinstance(item, ListGroup):
            groups.append((len(kept), item.label))
        else:
            kept.append(item)
    return tuple(kept), tuple(groups)


class FinderState(Model):
    """Items, the query, the ranked results and the marked one; drawn by `Finder`.

        FinderState(("src/app.py", "README.md")); FinderState((("Open file", "open"), ("Quit", "quit")))
        FinderState((("Open file", "open", "ctrl+o"),))      # a third item: a note drawn muted on the right
        FinderState((ListGroup("Pages"), "Home", "About"))   # a header, shown while the query is empty

    Typing filters; ↑/↓ (or ctrl+p/ctrl+n) and pgup/pgdn move the mark; the wheel moves it too. `marked` is the
    value of the marked result. esc is left to the app. Results are filtered incrementally (a longer query only
    looks at the previous results) and the last queries are cached.
    """

    items: tuple = ()
    query: Field = Field()
    index: int = 0  # position of the marked item in `results`
    groups: tuple[tuple[int, str], ...] = field(default=(), compare=False, repr=False)  # (first item, label)
    texts: tuple[str, ...] = field(default=(), compare=False, repr=False)
    lowered: tuple[str, ...] = field(default=(), compare=False, repr=False)
    results: tuple[int, ...] | None = field(default=None, compare=False, repr=False)  # indices into `items`
    cache: tuple[tuple[str, tuple[int, ...]], ...] = field(default=(), compare=False, repr=False)

    def __post_init__(self) -> None:
        if len(self.texts) != len(self.items):
            items, groups = _grouped(self.items)
            texts = tuple(_text_of(i) for i in items)
            object.__setattr__(self, "items", items)
            object.__setattr__(self, "groups", groups)
            object.__setattr__(self, "texts", texts)
            object.__setattr__(self, "lowered", tuple(t.lower() for t in texts))
            object.__setattr__(self, "results", None)
            object.__setattr__(self, "cache", (("", tuple(range(len(items)))),))
        if self.results is None:
            object.__setattr__(self, "results", self._filtered(self.query.value))
            object.__setattr__(self, "index", clamp(self.index, 0, max(0, len(self.matches) - 1)))

    # ------------------------------------------------------------ reading

    @property
    def matches(self) -> tuple[int, ...]:
        """Indices into `items` of the results, best first."""
        return self.results or ()

    @property
    def marked(self) -> Any:
        """The value of the marked result (None if nothing matches)."""
        found = self.matches
        return _value_of(self.items[found[self.index]]) if found else None

    def text(self, i: int) -> str:
        """Text of the item at index i of `items`."""
        return self.texts[i]

    def note(self, i: int) -> str:
        """Note of the item at index i of `items` ("" without one)."""
        return _note_of(self.items[i])

    # ------------------------------------------------------------ changing

    def with_items(self, items: Sequence[Any]) -> FinderState:
        """The same query over new items (e.g. when a background scan finishes)."""
        return FinderState(tuple(items), query=self.query)

    def search(self, text: str) -> FinderState:
        """Replace the query (as if typed)."""
        return self._requery(self.query.set_text(text))

    def move(self, delta: int) -> FinderState:
        return self.set(index=clamp(self.index + delta, 0, max(0, len(self.matches) - 1)))

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Key):
            return msg.name in MOVES or self.query.handles(msg)
        return isinstance(msg, (Paste, Scroll))

    def handle(self, msg: Any) -> FinderState:
        if isinstance(msg, Key) and msg.name in MOVES:
            return self.move(MOVES[msg.name])
        if isinstance(msg, (Key, Paste)):
            return self._requery(self.query.handle(msg))
        if isinstance(msg, Scroll):
            return self.move(msg.delta)
        return self

    # ------------------------------------------------------------ internals

    def _requery(self, query: Field) -> FinderState:
        if query.value == self.query.value:
            return self.set(query=query)
        results = self._filtered(query.value)
        kept = tuple((q, r) for q, r in self.cache if q != query.value)
        cache = (kept + ((query.value, results),))[-CACHE_SIZE:]
        if not any(q == "" for q, _ in cache):  # the full list stays: every query can start from it
            cache = ((("", tuple(range(len(self.items)))),) + cache)[-CACHE_SIZE:]
        return self.set(query=query, results=results, cache=cache, index=0)

    def _filtered(self, query: str) -> tuple[int, ...]:
        """Results for `query`, starting from the cached results of its longest cached prefix."""
        cached = dict(self.cache)
        if query in cached:
            return cached[query]
        base = max((q for q in cached if query.startswith(q)), key=len, default=None)
        candidates = cached[base] if base is not None else range(len(self.items))
        return rank(query, self.texts, self.lowered, candidates)


# ---------------------------------------------------------------- widget


class Finder(Widget):
    """The finder: query line with a result counter, the ranked list with the matched letters and a preview.

        Finder(m.files, on_pick=open_file, preview=show)    # open_file(m, value); show(value) -> a node
        Finder(m.cmds, side=False, height=10)               # preview below the list (or none, without `preview`)
        Finder(m.files, preview=show, boxed=True)           # the list in a box, the query over a rule inside it

    Typing filters; ↑/↓ (ctrl+p/ctrl+n), pgup/pgdn and the wheel move the mark; enter or a click on the marked
    row calls `on_pick(model, value)`. `preview(value)` builds the preview of the marked item; only the visible
    rows are drawn, so a list of 50,000 items costs the same as one of 50. Each row is a click target
    `(tag, index)`, where the tag is the `id` if given, else the widget.
    """

    __slots__ = ("boxed", "placeholder", "preview", "side", "title")
    own_targets = True
    default_focus = True  # drawn without an App it looks focused

    def __init__(self, state: FinderState, *, preview: Callable[[Any], Child] | None = None, side: bool = True,
                 placeholder: str = "search…", title: str | None = None, boxed: bool = False,
                 on_pick: Callable | None = None, value: Any = UNSET, key: Hashable | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, state=state, key=key, value=value, on={"pick": on_pick}, **layout)
        self.preview, self.side, self.boxed = preview, side, boxed
        self.placeholder, self.title = placeholder, title

    def handles(self, msg: Any) -> bool:
        state = self.state
        picks = "pick" in self.on
        if isinstance(msg, Click):
            row = self._clicked_row(msg.target)
            return row is not None and (picks or row != state.index)  # without on_pick the app gets the pick
        if is_wheel(msg):
            return True
        if getattr(msg, "name", None) in PICK_KEYS:
            return picks
        return state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        if isinstance(msg, Click):
            row = self._clicked_row(msg.target)
            if row == state.index:
                return state, ((("pick", state.marked),) if state.matches else ())
            return state.set(index=clamp(row or 0, 0, max(0, len(state.matches) - 1))), ()
        if isinstance(msg, Scroll):
            return state.move(msg.delta), ()
        if getattr(msg, "name", None) in PICK_KEYS:
            return state, ((("pick", state.marked),) if state.matches else ())
        return state.handle(msg), ()

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1 + DEFAULT_ROWS + (BOX_ROWS if self.boxed else 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.boxed:
            self._render_boxed(buf, rect)
            return
        self._query(buf, Rect(rect.x, rect.y, rect.w, 1))
        rows, pane = self._split(Rect(rect.x, rect.y + 1, rect.w, max(0, rect.h - 1)), gap=1)
        self._rows(buf, rows)
        self._pane(buf, pane)

    def _render_boxed(self, buf: Buffer, rect: Rect) -> None:
        """The list in a box of its own, with the query over a rule inside it; the preview is the box beside
        (or below) it."""
        box, pane = self._split(rect, gap=0)
        Panel(focused=bool(self.focused)).render(buf, box)
        inner = box.inset(1, 2, 1, 2)
        self._query(buf, Rect(inner.x, inner.y, inner.w, 1))
        if inner.h > 1:
            buf.put(inner.x, inner.y + 1, "─" * inner.w, as_style("$border").cell, inner)
        self._rows(buf, Rect(inner.x, inner.y + 2, inner.w, max(0, inner.h - 2)))
        self._pane(buf, pane)

    def _query(self, buf: Buffer, line: Rect) -> None:
        """The prompt, the text being typed and, at the right, how many items match."""
        s = self.state
        counter = f" {len(s.matches)}/{len(s.items)}"
        Text(PROMPT, style="$primary").render(buf, Rect(line.x, line.y, len(PROMPT), 1))
        Input(s.query, placeholder=self.placeholder, suffix=counter, style=self.style).pin(bool(self.focused))\
            .render(buf, Rect(line.x + len(PROMPT), line.y, max(0, line.w - len(PROMPT)), 1))

    def _split(self, body: Rect, gap: int) -> tuple[Rect, Rect]:
        """The area of the list and the one of the preview (empty without one): side by side, or stacked."""
        if self.preview is None:
            return body, Rect(body.x, body.y, 0, 0)
        if self.side:
            left = int(body.w * (1 - PREVIEW_RATIO))
            return (Rect(body.x, body.y, left, body.h),
                    Rect(body.x + left + gap, body.y, max(0, body.w - left - gap), body.h))
        top = int(body.h * (1 - PREVIEW_RATIO))
        return Rect(body.x, body.y, body.w, top), Rect(body.x, body.y + top, body.w, body.h - top)

    def _pane(self, buf: Buffer, rect: Rect) -> None:
        if rect.w <= 0 or rect.h <= 0 or self.preview is None:
            return
        marked = self.state.marked
        inner = self.preview(marked) if self.state.matches else Text("nothing to preview", style="$muted")
        title = self.title or (self.state.text(self.state.matches[self.state.index]) if self.state.matches else None)
        Panel(inner, title=title).render(buf, rect)

    def _rows(self, buf: Buffer, rect: Rect) -> None:
        s = self.state
        found = s.matches
        if not found:
            Text("nothing found", style="$muted").render(buf, Rect(rect.x + 2, rect.y, max(0, rect.w - 2), 1))
            return
        lines = self._lines()
        offset = first_shown(lines.index(s.index), rect.h)
        for r, at in enumerate(lines[offset : offset + rect.h]):
            line = Rect(rect.x, rect.y + r, rect.w, 1)
            if isinstance(at, str):
                Text(at, style=GROUP_STYLE, wrap=False).render(buf, line)
            else:
                self._row(buf, line, at)

    def _lines(self) -> Sequence[int | str]:
        """What each line shows: a position in the results, or the label of a header. The headers go away while
        there is a query: the results are ranked, not in the order of the groups.
        shortcut: with headers it walks over every item; fine for commands, not for a huge list."""
        s = self.state
        if s.query.value or not s.groups:
            return range(len(s.matches))
        lines: list[int | str] = list(range(len(s.matches)))
        for first, label in reversed(s.groups):
            lines.insert(first, label)
        return lines

    def _row(self, buf: Buffer, line: Rect, at: int) -> None:
        """The result at position `at`: the marker, its text with the matched letters and its note."""
        s = self.state
        item, marked = s.matches[at], at == s.index
        buf.regions.append(((self._tag(), at), line))
        if marked:
            buf.fill(line, " ", MARKED.cell)
            buf.put(line.x, line.y, MARKER, (MARKED | HIT).cell, line)
        text, note = s.text(item), s.note(item)
        shown = _highlight(text, s.query.value, MARKED if marked else None)
        shown.render(buf, Rect(line.x + 2, line.y, line.w - 2, 1))
        room = line.w - 2 - str_width(text) - NOTE_GAP  # the note gets what the text leaves, cut at its end
        if note and room > 0:
            note = truncate(note, room)
            look = (NOTE | MARKED) if marked else NOTE
            buf.put(line.x + line.w - str_width(note), line.y, note, look.cell, line)


def _highlight(text: str, query: str, base: Style | None) -> Text:
    """The text with the matched letters in the accent color."""
    found = fuzzy_match(query, text)
    hits = set(found[1]) if found else set()
    spans: list[tuple[str, Style | None]] = []
    start = 0
    for i in range(1, len(text) + 1):
        if i == len(text) or (i in hits) != (start in hits):
            spans.append((text[start:i], HIT if start in hits else None))
            start = i
    return Text(*((t, st) for t, st in spans), style=base, wrap=False)


# ---------------------------------------------------------------- dialog


FINDER_TAG = "finder"  # the click targets of the rows in the `find` dialog: (FINDER_TAG, index)


class FindDialog(Model):
    finder: FinderState
    title: str = "Find"
    preview: Callable[[Any], Child] | None = None
    boxed: bool = False


def _view(f: FindDialog) -> Align:
    if f.boxed:  # the boxes of the finder over the darkened screen, with no window around them
        width = FINDER_DIALOG_WIDTH if f.preview is not None else FINDER_DIALOG_PLAIN_WIDTH
        finder = Finder(f.finder, preview=f.preview, boxed=True, on_pick=_picked, id=FINDER_TAG, width=width,
                        height=FINDER_DIALOG_ROWS + BOX_ROWS)
        return Align(finder, "center", "middle", margin=1, backdrop=True, shadow=True, id=BACKDROP, grow=1)
    return Modal(
        Finder(f.finder, preview=f.preview, height=FINDER_DIALOG_ROWS, on_pick=_picked, id=FINDER_TAG),
        Text(""),
        Help([("↑/↓", "move"), ("enter", "pick"), ("esc", "cancel")], wrap=False),
        title=f.title,
        width=FINDER_DIALOG_WIDTH if f.preview is not None else FINDER_DIALOG_PLAIN_WIDTH,
    )


def _picked(f: FindDialog, value: Any) -> tuple[FindDialog, Pop]:
    return f, answer("pick", value)


def find(items: Sequence[Any], *, on_pick: Callable | None = None, on_cancel: Callable | None = None,
         preview: Callable[[Any], Child] | None = None, title: str = "Find", query: str = "",
         boxed: bool = False) -> Push:
    """Fuzzy finder in a modal: calls `on_pick(model, value)` or `on_cancel(model)`. Items: str, (text, value) or
    (text, value, note), the note drawn muted on the right (a command palette: the command's key or help). A
    `ListGroup(label)` among them is a header, shown until something is typed.

        return m, find(m.files, on_pick=open_file, preview=show)
        return m, find([("Save", "save", "ctrl+s"), ("Quit", "quit", "q")], title="Commands", on_pick=run)
        return m, find(m.files, on_pick=open_file, preview=show, boxed=True)   # boxes, no window around them

    `boxed=True` draws the finder's boxed look (`Finder(boxed=True)`) over the darkened screen, without the
    window, its title or the line of keys.
    """
    state = FinderState(tuple(items), query=Field(query))
    return dialog(FindDialog(state, title, preview, boxed), _view, on_pick=on_pick, on_cancel=on_cancel)
