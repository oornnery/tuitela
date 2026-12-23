"""`Patched` and the `Field` over it: the same text as a plain str, put together only when `value` is read."""

import copy
import random

import pytest

from tuitela import App, Field, Key, ModalEditor, Model, TextArea
from tuitela.core import patched as patched_module
from tuitela.core import state
from tuitela.core.keys import Paste
from tuitela.core.patched import Patched, patched
from tuitela.core.state import lines_of
from tuitela.testing import Tester
from tuitela.widgets.editor.modal import ModalEditorState

BIG = "one line of text\n" * 2000


@pytest.fixture
def small_limits(monkeypatch):
    monkeypatch.setattr(patched_module, "PATCH_MAX", 12)
    monkeypatch.setattr(state, "LINES_CACHED_FROM", 0)
    monkeypatch.setattr(state, "LINE_BLOCK", 7)
    monkeypatch.setattr(state, "_lines", {})


def assert_reads_as(text: Patched, plain: str, rng: random.Random) -> None:
    assert len(text) == len(plain) and text.isascii() in (plain.isascii(), False)
    for _ in range(8):
        a, b = rng.randint(-3, len(plain) + 3), rng.randint(-3, len(plain) + 3)
        assert text[a:b] == plain[a:b] and text[a:] == plain[a:] and text[:b] == plain[:b]
        for ch in "a\né":
            assert text.count(ch, a, b) == plain.count(ch, a, b)
            assert text.find(ch, a, b) == plain.find(ch, a, b) and text.find(ch, a) == plain.find(ch, a)
            assert text.rfind(ch, a, b) == plain.rfind(ch, a, b)
    assert [text[i] for i in range(-len(plain), len(plain))] == list(plain + plain)
    assert text.joined is None  # none of it put the text together
    assert text[::-1] == plain[::-1] and str(text) == plain and text == plain and hash(text) == hash(plain)


def test_a_patched_text_reads_as_the_str_it_stands_for(small_limits):
    rng = random.Random(3)
    for _ in range(150):
        plain = "".join(rng.choice("ab\né") for _ in range(rng.randint(0, 40)))
        text = plain
        for _ in range(12):
            a = rng.randint(0, len(plain))
            b = min(len(plain), a + rng.choice([0, 0, 1, 5]))
            inserted = "".join(rng.choice("xa\n") for _ in range(rng.choice([0, 1, 1, 9])))
            text, plain = patched(text, a, b, inserted), plain[:a] + inserted + plain[b:]
            assert_reads_as(Patched(text.base, text.start, text.end, text.mid), plain, rng)


def test_an_index_past_the_end_fails():
    with pytest.raises(IndexError):
        Patched("abc", 1, 2, "")[2]


KEYS = ("a", " ", "enter", "tab", "backspace", "delete", "left", "right", "up", "down", "home", "end", "ctrl+left",
        "ctrl+right", "ctrl+w", "ctrl+u", "ctrl+delete", "shift+left", "shift+right", "ctrl+z", "ctrl+z", "ctrl+y")


def test_random_edits_give_the_same_field_as_a_plain_str(small_limits, monkeypatch):
    def plain_splice(value, start, end, text):
        return str(value)[:start] + text + str(value)[end:]

    splice = state._spliced
    rng = random.Random(11)
    for _ in range(60):
        field = plain = Field("ab cd\nefg h\n\nlast é", cursor=rng.randint(0, 19), multiline=True)
        lines_of(field.content)
        for _ in range(40):
            msg = Paste("x\ny z") if rng.random() < 0.1 else Key(rng.choice(KEYS))
            monkeypatch.setattr(state, "_spliced", splice)
            field = field.handle(msg)
            monkeypatch.setattr(state, "_spliced", plain_splice)
            plain = plain.handle(msg)
            index, want = lines_of(field.content), plain.value.split("\n")
            assert index.count == len(want) and index.window(0, index.count) == want
            assert [field.content[a:b] for a, b in index.spans(0, index.count)] == want
            assert (field.cursor, field.anchor) == (plain.cursor, plain.anchor)
            if rng.random() < 0.3:
                assert field.value == plain.value and type(field.value) is str and field == plain


class Notes(Model):
    body: Field = Field(BIG, cursor=len(BIG) // 2, multiline=True)
    editor: ModalEditorState = ModalEditorState().load(BIG)
    text: str = ""


def area(m: Notes):
    return TextArea(m.body, grow=1)


def wrapped_area(m: Notes):
    return TextArea(m.body, wrap=True, grow=1)


def editor(m: Notes):
    return ModalEditor(m.editor, grow=1)


def wrapped_editor(m: Notes):
    return ModalEditor(m.editor, wrap=True, grow=1)


@pytest.fixture
def joins(monkeypatch):
    """The texts put together by `Patched` during the test."""
    seen: list[int] = []
    join = Patched.__str__

    def spy(self):
        if self.joined is None:
            seen.append(len(self))
        return join(self)

    monkeypatch.setattr(Patched, "__str__", spy)
    return seen


@pytest.mark.parametrize("view", [area, wrapped_area])
def test_typing_in_a_big_text_area_never_puts_the_text_together(view, joins):
    t = Tester(App(Notes(), view), (40, 8)).press(*"hello", "enter", "x", "backspace", "left", "up", "ctrl+z")
    assert joins == [] and "value" not in t.model.body.__dict__
    assert "hello" in t.model.body.value


@pytest.mark.parametrize("view", [editor, wrapped_editor])
def test_insert_mode_in_a_big_text_puts_it_together_once_for_the_dirty_mark(view, joins):
    t = Tester(App(Notes(), view), (40, 8)).press("5", "j", "i", "x")
    first = len(joins)
    t.press(*"hello", "enter", "x", "backspace", "left", "up", "esc")
    assert first <= 1 and len(joins) == first
    assert "hello" in t.model.editor.text


class Draft(Field):
    value: str = "draft"


def test_a_field_with_its_own_default_text_keeps_the_edits_of_a_big_one():
    assert Draft().value == "draft"
    edited = Draft(BIG, cursor=0).handle(Key("x")).handle(Key("y"))
    assert edited.value == "xy" + BIG and edited.content == edited.value


def write_text(m: Notes, text: str) -> Notes:
    return m.set(text=text)


def test_on_change_still_gets_the_whole_text_as_a_str():
    def listening(m: Notes):
        return TextArea(m.body, on_change=write_text, grow=1)

    t = Tester(App(Notes(), listening), (40, 8)).press("x")
    assert type(t.model.text) is str and t.model.text == t.model.body.value and len(t.model.text) == len(BIG) + 1
    before = t.model.text
    assert t.press("left").model.text is before


def test_an_edited_field_is_equal_copied_like_a_new_one():
    field = Field(BIG, cursor=3, multiline=True).handle(Key("x"))
    ready = Field(BIG[:3] + "x" + BIG[3:], cursor=4, multiline=True)
    assert isinstance(field.content, Patched)
    for same in (copy.copy(field), copy.deepcopy(field), field.set(typing=False)):
        assert same.value == ready.value and same == ready and hash(same) == hash(ready)
    value = field.value
    assert field.content is value  # once read, the field holds the str
    assert "onex line" in repr(Field(BIG, cursor=3).handle(Key("x")))
    with pytest.raises(AttributeError, match="no attribute 'valeu'"):
        getattr(field, "valeu")  # noqa: B009
