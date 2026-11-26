"""LogHandler: records of the `logging` module, from any thread, reach the App as `Logged` messages."""

import logging
import threading

from tuitela import App, Log, LogState, Model, Update
from tuitela.widgets.data.log import Logged, LogHandler, level_of


class Doc(Model):
    log: LogState = LogState()


update = Update()


@update.on(Logged)
def logged(m: Doc, msg: Logged) -> Doc:
    return m.set(log=m.log.write(msg.text, msg.level))


def view(m: Doc):
    return Log(m.log)


def test_levels_of_the_logging_module_map_to_the_log_levels():
    assert level_of(logging.DEBUG) == "debug"
    assert level_of(logging.INFO) == "info"
    assert level_of(logging.WARNING) == "warning"
    assert level_of(logging.ERROR) == "error"
    assert level_of(logging.CRITICAL) == "error"


def test_records_from_a_thread_and_from_before_the_start_show_in_the_log():
    handler = LogHandler()
    logger = logging.getLogger("tuitela.test.handler")
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    logger.warning("before the app")  # kept until the App listens

    def worker() -> None:
        logger.error("from a thread")

    async def script(pilot):
        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()
        await pilot.wait_for("from a thread")

    try:
        final = App(Doc(), update, view, init=handler.listen).run(autopilot=script, headless=True, size=(40, 6))
    finally:
        logger.removeHandler(handler)
    assert [(line.text, line.level) for line in final.log.lines] == [
        ("before the app", "warning"), ("from a thread", "error"),
    ]

