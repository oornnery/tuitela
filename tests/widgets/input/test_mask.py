"""Masked input: `Input(m.phone, mask="(00) 00000-0000")`."""

import pytest

from tuitela import App, Col, Field, Input, Model, Update
from tuitela.testing import Tester
from tuitela.widgets.input.mask import apply_mask, fits, unmask

PHONE = "(00) 00000-0000"
PLATE = "aaa-0000"


class Contact(Model):
    phone: Field = Field()
    plate: Field = Field()
    typed: tuple = ()


def typed(m: Contact, text: str) -> Contact:
    return m.set(typed=(*m.typed, text))


def view(m: Contact):
    return Col(Input(m.phone, mask=PHONE, on_change=typed), Input(m.plate, mask=PLATE))


def app(model: Contact | None = None) -> Tester:
    return Tester(App(model or Contact(), Update(), view), (40, 4))


def test_typing_fills_the_fixed_characters_and_drops_what_does_not_fit():
    t = app().type("11x98765")
    assert t.model.phone.value == "(11) 98765" and t.model.phone.cursor == len("(11) 98765")
    assert unmask(t.model.phone.value, PHONE) == "1198765"
    assert t.model.typed[-1] == "(11) 98765" and "x" not in "".join(t.model.typed)
    assert "(11) 98765-____" in t.screen()  # what is left of the mask shows after the text


def test_backspace_goes_over_the_fixed_characters():
    t = app().type("119")
    assert t.model.phone.value == "(11) 9"
    t.press("backspace")
    assert t.model.phone.value == "(11" and t.model.phone.cursor == len("(11")
    t.press("backspace", "backspace")
    assert t.model.phone.value == ""


def test_the_cursor_skips_the_fixed_characters():
    t = app(Contact(phone=Field("(11) 98765-4321"))).press("home")
    assert t.model.phone.cursor == 1  # before the first digit, after "("
    t.press("right", "right")
    assert t.model.phone.cursor == len("(11) ")  # ") " skipped
    t.press("left")
    assert t.model.phone.cursor == len("(1")
    t.press("end", "left")
    assert t.model.phone.cursor == len("(11) 98765-432")


def test_typing_in_the_middle_keeps_the_format():
    t = app(Contact(phone=Field("(11) 9876"))).press("home", "right", "right").type("5")
    assert t.model.phone.value == "(11) 59876"


def test_paste_is_filtered_through_the_mask():
    t = app().paste("(21) 9 1234-5678 99")
    assert t.model.phone.value == "(21) 91234-5678" and unmask(t.model.phone.value, PHONE) == "21912345678"


def test_letters_and_digits_have_their_own_places():
    t = app().press("tab").type("ab1c2")
    assert t.model.plate.value == "abc-2"


def test_mask_helpers_and_a_mask_without_places():
    assert apply_mask("119", PHONE) == "(11) 9" and apply_mask("", PHONE) == ""
    assert fits("12", PHONE) and not fits("1a", PHONE) and not fits("1" * 12, PHONE)
    with pytest.raises(ValueError, match="nothing to type"):
        Input(Field(), mask="--")
