from tuitela import Field, ListState, Model
from tuitela.core.wiring import index


class Page(Model):
    name: Field = Field("x")
    items: ListState = ListState(("a",))
    count: int = 0


class Demo(Model):
    pages: tuple[Page, ...] = (Page(), Page())


def test_each_instance_gets_its_own_default_states():
    a, b = Page(), Page()
    assert a.name is not b.name and a.items is not b.items
    assert a == b  # same values


def test_two_pages_of_one_class_are_wired_without_error():
    assert len(index(Demo())) >= 4
