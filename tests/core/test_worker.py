"""Workers: a cancelled generator job delivers nothing more."""

import threading

from tuitela.core.worker import _drain, work


def test_value_produced_while_cancelling_is_not_emitted() -> None:
    stop = threading.Event()
    closed: list[bool] = []

    def job():
        try:
            yield 1
            stop.set()  # the cancel lands while the generator is busy producing the next value
            yield 2
            yield 3
        finally:
            closed.append(True)

    emitted: list[int] = []
    assert _drain(work(job), stop, emitted.append) is None
    assert emitted == [1]
    assert closed == [True]


def test_generator_return_value_survives() -> None:
    def job():
        yield 1
        return "done"

    emitted: list[int] = []
    assert _drain(work(job), threading.Event(), emitted.append) == "done"
    assert emitted == [1]
