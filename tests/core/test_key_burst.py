from tuitela import App, Model, Slider, Update
from tuitela.core.keys import Key
from tuitela.testing import Tester


class Volume(Model):
    level: int = 0


def changed(m: Volume, level: int) -> Volume:
    return m.set(level=level)


def view(m: Volume):
    return Slider(m.level, maximum=10, on_change=changed)


def test_keys_read_together_each_move_a_plain_value_widget():
    t = Tester(App(Volume(), Update(), view), (20, 3))
    for _ in range(3):  # one terminal read: no frame drawn between the keys
        t.app._apply(Key("right"))
    assert t.model.level == 3
