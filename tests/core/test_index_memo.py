"""`index` reuses the parts of the model that did not change, and `arity` is kept per callable: same answers."""

import pytest

from tuitela import Field, Model
from tuitela.core import wiring
from tuitela.core.wiring import arity, index, set_path

ROWS = 300


class Entry(Model):
    text: str = ""
    note: Field | None = None


class Chat(Model):
    entries: tuple = ()
    draft: Field = Field()
    pages: tuple = ()


def fresh(model) -> dict:
    """The index walked from scratch."""
    wiring._memo = {}
    return index(model)


def chat() -> Chat:
    entries = tuple(Entry(f"message {i}", Field(str(i)) if i % 50 == 0 else None) for i in range(ROWS))
    return Chat(entries=entries, pages=(("a", Field()), ("b", (Field(), Entry("x", Field())))))


def test_each_change_gives_the_index_walked_from_scratch():
    m = chat()
    assert len(index(m)) == ROWS // 50 + 4  # the notes, the draft and the three states in the pages
    steps = [
        lambda m: m.set(draft=Field("typed")),
        lambda m: m.set(entries=(*m.entries, Entry("new", Field()))),
        lambda m: set_path(m, ("entries", 50, "note"), Field("edited")),
        lambda m: m.set(entries=m.entries[1:]),  # every position moves
        lambda m: m.set(pages=(m.pages[1], m.pages[0])),
        lambda m: m.set(pages=()),
    ]
    for step in steps:
        m = step(m)
        kept = index(m)
        assert kept == fresh(m)
        index(m)  # the memo holds this model again


def test_a_state_in_two_places_fails_even_when_both_parts_were_indexed_before():
    shared = Field()
    m = Chat(entries=(Entry("a", shared),), pages=(Field(),))
    index(m)
    with pytest.raises(ValueError, match="two fields"):
        index(m.set(pages=(Entry("b", shared),)))


def test_a_state_in_a_dict_still_fails():
    class Holder(Model):
        fields: dict = None  # type: ignore[assignment]  # ty: ignore[invalid-assignment]
        draft: Field = Field()

    ok = Holder(fields={"a": 1})
    index(ok)
    with pytest.raises(TypeError, match="tuple"):
        index(ok.set(fields={"a": Field()}))


def test_arity_is_kept_and_works_for_callables_that_cannot_be_hashed():
    class Unhashable:
        __hash__ = None  # type: ignore[assignment]

        def __call__(self, model, value):
            return model

    def two(model, value):
        return model

    assert arity(two) == 2 and arity(two) == 2
    assert arity(lambda m: m) == 1
    assert arity(Unhashable()) == 2
    assert arity(print) >= 0
