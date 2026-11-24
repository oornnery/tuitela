"""Masks for `Input(m.phone, mask="(00) 00000-0000")`.

In a mask, `0` is a digit, `a` a letter and `*` any character; every other character is fixed: it is typed for
you, the cursor skips it and backspace goes over it. The field keeps the formatted text ("(11) 98765-4321");
`unmask(text, mask)` gives the typed characters alone ("11987654321").
"""

from __future__ import annotations

from functools import lru_cache

from ...core.keys import Key, Paste
from ...core.state import Field

DIGITS = "0123456789"
SLOTS = "0a*"
HISTORY_KEYS = ("ctrl+z", "ctrl+y")  # undo/redo work on the formatted text itself


def _accepts(slot: str, ch: str) -> bool:
    if slot == "0":
        return ch in DIGITS
    if slot == "a":
        return ch.isalpha()
    return ch.isprintable()


@lru_cache(maxsize=64)
def slots(mask: str) -> tuple[int, ...]:
    """Positions of the characters the user types (`0`, `a`, `*`) in `mask`."""
    found = tuple(i for i, ch in enumerate(mask) if ch in SLOTS)
    if not found:
        raise ValueError(f"mask {mask!r} has nothing to type: use 0 (digit), a (letter) or * (any)")
    return found


def fits(raw: str, mask: str) -> bool:
    """True when every typed character fits its place in the mask."""
    places = slots(mask)
    return len(raw) <= len(places) and all(_accepts(mask[i], ch) for i, ch in zip(places, raw, strict=False))


def apply_mask(raw: str, mask: str) -> str:
    """The typed characters with the fixed ones of the mask, up to the last typed one: "119" -> "(11) 9"."""
    out, used = [], 0
    for ch in mask:
        if used == len(raw):
            break
        if ch in SLOTS:
            out.append(raw[used])
            used += 1
        else:
            out.append(ch)
    return "".join(out)


def unmask(text: str, mask: str) -> str:
    """The typed characters of a masked text, without the fixed ones: "(11) 98765-4321" -> "11987654321"."""
    return "".join(text[i] for i in slots(mask) if i < len(text))


def _to_raw(pos: int, text: str, mask: str) -> int:
    end = min(pos, len(text))
    return sum(1 for i in slots(mask) if i < end)


def _to_text(at: int, text: str, mask: str) -> int:
    places = slots(mask)
    return min(places[at], len(text)) if at < len(places) else len(text)


def _paste(plain: Field, text: str, mask: str) -> Field:
    """Type the pasted characters one by one; those that do not fit the next place are dropped."""
    for ch in text:
        typed = plain.handle(Key(ch))
        if fits(typed.value, mask):
            plain = typed
    return plain


def mask_edit(field: Field, msg: object, mask: str) -> Field:
    """Apply a key or paste to a masked field: the edit happens on the typed characters alone, then the text is
    formatted again. An edit that would not fit the mask leaves the field as it was."""
    if getattr(msg, "name", None) in HISTORY_KEYS:
        return field.handle(msg)
    anchor = None if field.anchor is None else _to_raw(field.anchor, field.value, mask)
    plain = Field(unmask(field.value, mask), _to_raw(field.cursor, field.value, mask), anchor=anchor)
    if isinstance(msg, Paste):
        edited = _paste(plain, msg.text, mask)
    else:
        edited = plain.handle(msg)
        if not fits(edited.value, mask):
            return field
    text = apply_mask(edited.value, mask)
    cursor = _to_text(edited.cursor, text, mask)
    new_anchor = None if edited.anchor is None else _to_text(edited.anchor, text, mask)
    changed = field if text == field.value else field.set_text(text)
    return changed.set(cursor=cursor, anchor=new_anchor)
