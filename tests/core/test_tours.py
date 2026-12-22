"""Tour files: a recorded tour's steps as data, checked before anything runs, and played with the tour's pace."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

from tuitela.core import tours
from tuitela.core.cues import Clock
from tuitela.core.tours import TourError, build_app, read_tour, run_tour

TODO_TOUR = Path(__file__).parents[2] / "docs" / "tours" / "todo.toml"
needs_toml = pytest.mark.skipif(sys.version_info < (3, 11), reason="tour files are read with tomllib (3.11)")
APP = """
from tuitela import App, Col, Key, Model, Text, Update


class Notes(Model):
    text: str = ""


def typed(m, key):
    return m.set(text=m.text + key.name)


update = Update()
update.on(Key)(typed)


def view(m):
    return Col(Text(m.text or "-"), Text("go", id=("go", 1)))


def tour_app():
    return App(Notes(), update, view)
"""


class FakeClock(Clock):
    """The tour's clock in tests: `sleep` moves the time on at once."""

    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.t += seconds
        await asyncio.sleep(0)


def write_tour(folder: Path, body: str, steps: str = '{ type = "hi" }') -> Path:
    (folder / "notes.py").write_text(APP, encoding="utf-8")
    path = folder / "notes.toml"
    path.write_text(f'app = "notes.py:tour_app"\ncast = "notes.cast"\nsteps = [{steps}]\n{body}', encoding="utf-8")
    return path


def played(path: Path, out: Path | None = None):
    tour = read_tour(path, out)
    app = build_app(tour)
    app._clock = FakeClock()
    return tour, run_tour(tour, app), app._clock


@needs_toml
def test_the_todo_tour_checks_clears_and_adds_and_writes_its_files(tmp_path):
    tour, final, clock = played(TODO_TOUR, tmp_path)
    assert [t.title for t in final.todos.items] == ["buy milk"] and final.done == 0
    assert tour.outputs == (tmp_path / "todo.cast", tmp_path / "todo.svg", tmp_path / "todo-added.svg")
    assert all(p.exists() for p in tour.outputs) and not (TODO_TOUR.parent / "todo.cast").exists()
    lines = (tmp_path / "todo.cast").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0])["width"] == 60
    assert json.loads(lines[-1])[0] == pytest.approx(clock.t, abs=1.0)  # the cast follows the tour's pace
    # a rest of 0.6 s after two clicks, four keys and the text, 0.08 s between the characters of "buy milk" and the
    # pause of 1 s: the tour's time, and nobody waited for it
    assert clock.t == pytest.approx(7 * 0.6 + 7 * 0.08 + 1)
    frames = (tmp_path / "todo.svg").read_text(encoding="utf-8")  # every frame of the cast, as text
    assert "nothing to do" in frames and "task added" in frames
    assert "task added" in (tmp_path / "todo-added.svg").read_text(encoding="utf-8")


@needs_toml
def test_steps_are_read_as_data_and_targets_become_tuples(tmp_path):
    steps = ('{ press = "a" }, { press = ["b", "c"] }, { click = ["go", 1] }, { hover = "go" }, { pause = 0.5 }, '
             '{ wait_for = "-" }, { screenshot = "shots/one.txt" }')
    tour = read_tour(write_tour(tmp_path, "size = [30, 4]\n[tour]\nstep = 0.1\npointer = false\n", steps))
    assert tour.steps == (("press", ("a",)), ("press", ("b", "c")), ("click", ("go", 1)),
                          ("hover", "go"), ("pause", 0.5), ("wait_for", "-"),
                          ("screenshot", tmp_path / "shots" / "one.txt"))
    assert tour.size == (30, 4) and tour.pace.step == 0.1 and not tour.pace.pointer


@needs_toml
def test_a_module_function_returning_an_app_runs_and_a_missing_target_names_its_step(tmp_path):
    _, final, _ = played(write_tour(tmp_path, "", '{ type = "hi" }, { click = ["go", 1] }'))
    assert final.text == "hi" and (tmp_path / "notes.cast").exists()
    with pytest.raises(TourError, match=r"step 2 \(click\): target is not on screen: \('go', 2\)"):
        played(write_tour(tmp_path, "", '{ type = "hi" }, { click = ["go", 2] }'))


@needs_toml
def test_the_app_can_be_a_module_on_the_import_path(tmp_path, monkeypatch):
    write_tour(tmp_path, "")
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / "by_name.toml").write_text('app = "notes:tour_app"\ncast = "n.cast"\nsteps = [{ type = "ok" }]\n',
                                           encoding="utf-8")
    _, final, _ = played(tmp_path / "by_name.toml")
    assert final.text == "ok"


@needs_toml
@pytest.mark.parametrize(("body", "steps", "message"), [
    ("", '{ type = "hi" }, { jump = 1 }', "step 2: unknown step 'jump'"),
    ("", '{ type = "hi", press = "a" }', "step 1: a step is a table with one key"),
    ("", '{ type = 3 }', "step 1: type takes a text"),
    ("", '{ press = [] }', "step 1: press takes a key name or a list of them"),
    ("", '{ click = [["a"]] }', "step 1: click takes a target"),
    ("", '{ pause = -1 }', "step 1: pause takes seconds"),
    ("", '{ screenshot = "../out.svg" }', "step 1: screenshot .* outside"),
    ("", '{ screenshot = "/tmp/out.svg" }', "step 1: screenshot .* outside"),
    ("size = [0, 5]\n", "", "size takes"),
    ('size = "big"\n', "", "size takes"),
    ("svg = 3\n", "", "svg takes a path"),
    ("colour = 1\n", "", "unknown key 'colour'"),
    ("[tour]\nspeed = 2\n", "", r"\[tour\]: unknown key 'speed'"),
    ('[tour]\npointer = "yes"\n', "", r"\[tour\]: pointer takes true or false"),
    ("[tour]\nstep = -1\n", "", r"\[tour\]: Tour: step takes seconds"),
])
def test_a_bad_tour_file_fails_with_a_message_that_names_the_place(tmp_path, body, steps, message):
    with pytest.raises(TourError, match=message):
        read_tour(write_tour(tmp_path, body, steps or '{ type = "hi" }'))


@needs_toml
def test_missing_keys_bad_toml_and_a_missing_app_fail_clearly(tmp_path):
    (tmp_path / "a.toml").write_text('cast = "a.cast"\nsteps = []\n', encoding="utf-8")
    with pytest.raises(TourError, match="missing key 'app'"):
        read_tour(tmp_path / "a.toml")
    (tmp_path / "b.toml").write_text("app = \n", encoding="utf-8")
    with pytest.raises(TourError, match="not valid TOML"):
        read_tour(tmp_path / "b.toml")
    (tmp_path / "c.toml").write_text('app = "gone.py:App"\ncast = "c.cast"\nsteps = []\n', encoding="utf-8")
    with pytest.raises(TourError, match="no such file"):
        build_app(read_tour(tmp_path / "c.toml"))
    write_tour(tmp_path, "")
    (tmp_path / "d.toml").write_text('app = "notes.py:nothing"\ncast = "d.cast"\nsteps = []\n', encoding="utf-8")
    with pytest.raises(TourError, match="has no 'nothing'"):
        build_app(read_tour(tmp_path / "d.toml"))


def test_tour_files_need_python_3_11(tmp_path, monkeypatch):
    monkeypatch.setattr(tours.sys, "version_info", (3, 10, 0))
    with pytest.raises(TourError, match=r"Python 3\.11 or newer"):
        read_tour(write_tour(tmp_path, ""))
