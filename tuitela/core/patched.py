"""`Patched`: a big text with one span replaced, without copying the text on every key.

    text = patched(big, 10, 12, "new")   # reads as big[:10] + "new" + big[12:]
    str(text)                            # the whole text: built once, when somebody asks for it
"""

from __future__ import annotations

from collections.abc import Iterator

PATCH_MAX = 1 << 13  # characters the replaced span may hold; past it (or far from it) an edit joins the text once


class Patched:
    """`base` with [start, end) replaced by `mid`. Reads as the str it stands for (length, index, slice, `count`,
    `find`, `rfind`, `==`); slices are plain str. Never changes, but for the joined text it keeps."""

    __slots__ = ("base", "end", "joined", "mid", "start")

    def __init__(self, base: str, start: int, end: int, mid: str) -> None:
        self.base, self.start, self.end, self.mid = base, start, end, mid
        self.joined: str | None = None

    def __str__(self) -> str:
        if self.joined is None:
            self.joined = "".join((self.base[: self.start], self.mid, self.base[self.end :]))
        return self.joined

    def __repr__(self) -> str:
        return repr(str(self))

    def __len__(self) -> int:
        return self.start + len(self.mid) + len(self.base) - self.end

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, (str, Patched)):
            return NotImplemented
        return self is other or (len(self) == len(other) and str(self) == str(other))

    def __hash__(self) -> int:
        return hash(str(self))

    def __getitem__(self, key: int | slice) -> str:
        if isinstance(key, int):
            i = key + len(self) if key < 0 else key
            if not 0 <= i < len(self):
                raise IndexError("text index out of range")
            return self[i : i + 1]
        lo, hi, step = key.indices(len(self))
        if step != 1:
            return str(self)[key]
        hi = max(lo, hi)  # an empty slice, not one that wraps to the end of the base
        if hi <= self.start:  # most reads are on one side of the edit
            return self.base[lo:hi]
        moved = self.start + len(self.mid) - self.end
        if lo >= self.end + moved:
            return self.base[lo - moved : hi - moved]
        return "".join(text[a:b] for text, a, b, _ in self._parts(lo, hi))

    def _parts(self, lo: int, hi: int) -> Iterator[tuple[str, int, int, int]]:
        """The pieces that make up [lo, hi): (text, from, to, what to add to its indexes to get this text's)."""
        after = self.start + len(self.mid)  # where the base goes on
        moved = after - self.end
        if lo < min(hi, self.start):
            yield self.base, lo, min(hi, self.start), 0
        if max(lo, self.start) < min(hi, after):
            yield self.mid, max(lo, self.start) - self.start, min(hi, after) - self.start, self.start
        if max(lo, after) < hi:
            yield self.base, max(lo, after) - moved, hi - moved, moved

    def isascii(self) -> bool:
        """False too when only the replaced part of the base is not ASCII."""
        return self.base.isascii() and self.mid.isascii()

    def count(self, char: str, lo: int = 0, hi: int | None = None) -> int:
        """As the str methods, for one character (as `find` and `rfind`)."""
        lo, hi, _ = slice(lo, hi).indices(len(self))
        return sum(text.count(char, a, b) for text, a, b, _ in self._parts(lo, hi))

    def find(self, char: str, lo: int = 0, hi: int | None = None) -> int:
        lo, hi, _ = slice(lo, hi).indices(len(self))
        found = (i + add for text, a, b, add in self._parts(lo, hi) if (i := text.find(char, a, b)) >= 0)
        return next(found, -1)

    def rfind(self, char: str, lo: int = 0, hi: int | None = None) -> int:
        lo, hi, _ = slice(lo, hi).indices(len(self))
        parts = reversed(list(self._parts(lo, hi)))
        return next((i + add for text, a, b, add in parts if (i := text.rfind(char, a, b)) >= 0), -1)


Content = str | Patched  # what a `Field` holds: a small text is always a str


def patched(text: Content, start: int, end: int, inserted: str) -> Patched:
    """`text` with [start, end) replaced by `inserted`. An edit close to the last one grows its span; one far from it
    joins the text and starts a new span."""
    if isinstance(text, str):
        return Patched(text, start, end, inserted)
    after = text.start + len(text.mid)
    lo, hi = min(start, text.start), max(end, after)
    if hi - lo - (end - start) + len(inserted) > PATCH_MAX:
        return Patched(str(text), start, end, inserted)
    return Patched(text.base, lo, text.end + hi - after, text[lo:start] + inserted + text[end:hi])
