"""Progress of tasks (Task: count, rate and ETA on the App's clock, chosen columns, several aligned rows) and the
looks of the bar."""

import pytest

from tuitela import App, Model, Update
from tuitela.render.node import RenderContext, render, render_to_string
from tuitela.testing import Tester
from tuitela.widgets.feedback.progress import TASK_REFRESH, Progress, Task

START = 100.0


def draw(node, w: int, h: int = 1, now: float = START):
    return render(node, w, h, ctx=RenderContext({}, None, now=now))


def copying() -> Task:
    return Task("copy", total=10).start(now=START).advance(4, now=START + 2)


def test_a_task_counts_its_rate_and_eta_on_the_clock():
    t = copying()
    assert t.ratio() == 0.4 and t.rate(START + 2) == 2 and t.eta(START + 2) == 3 and t.elapsed(START + 2) == 2
    waiting = Task(total=10)
    assert waiting.rate(START) is None and waiting.eta(START) is None and waiting.elapsed(START) == 0
    done = t.advance(99, now=START + 5)
    assert done.done == 10 and done.finished and done.eta(START + 5) == 0  # it stops at its total
    assert Task(total=5).advance(now=START).started == START  # the first step starts the clock
    with pytest.raises(ValueError, match="total"):
        Task(total=-1)


def test_a_task_row_shows_its_name_bar_count_percent_and_eta():
    line = draw(Progress(copying()), 40, now=START + 2).lines()[0]
    assert line.startswith("copy ━") and line.endswith(" 4/10  40% 00:03")


def test_columns_choose_what_a_row_shows():
    line = draw(Progress(copying(), columns=("bar", "rate", "elapsed")), 30, now=START + 2).lines()[0]
    assert line.endswith(" 2.0/s 00:02") and line.startswith("━")
    unknown = draw(Progress(Task(total=3), columns=("rate", "eta")), 20).lines()[0]
    assert unknown.strip() == "--/s --:--"  # not started: nothing to measure yet
    with pytest.raises(ValueError, match="column"):
        Progress(copying(), columns=("speed",))  # ty: ignore[invalid-argument-type]


def test_the_bar_keeps_its_width_as_the_count_and_rate_grow():
    columns: tuple = ("bar", "count", "rate")
    task = Task(total=100).start(now=START).advance(4, now=START + 2)  # 4/100 at 2.0/s
    early = draw(Progress(task, columns=columns), 40, now=START + 2).lines()[0]
    later = draw(Progress(task.advance(36, now=START + 3), columns=columns), 40, now=START + 3).lines()[0]
    assert later.endswith(" 40/100 13.3/s")
    assert early.count("━") + early.count("─") == later.count("━") + later.count("─")


def test_several_tasks_are_rows_with_aligned_columns():
    tasks = (Task("a", done=5, total=10), Task("longer", done=100, total=100))
    lines = draw(Progress(tasks, columns=("name", "bar", "count")), 30, 2).lines()
    assert lines[0].index("━") == lines[1].index("━") == len("longer ")  # the bars start together
    assert lines[0].endswith("   5/10") and lines[1].endswith("100/100")  # counts aligned on the right
    assert lines[1].count("━") == lines[0].count("━") + lines[0].count("─")  # the finished one is full


def test_the_eta_survives_the_clock_float_noise():
    since = 62.01  # (62.01 + 2) - 62.01 is 1.99999999999999
    t = Task(total=10).start(now=since).advance(5, now=since + 2)
    assert draw(Progress(t, columns=("eta",)), 10, now=since + 2).lines()[0].strip() == "00:02"


def test_a_running_task_asks_for_redraws_only_while_a_time_column_shows():
    assert draw(Progress(copying()), 40).refresh == TASK_REFRESH
    assert draw(Progress(copying(), columns=("bar", "count")), 40).refresh is None
    assert draw(Progress(copying().advance(6, now=START + 3)), 40).refresh is None  # finished: nothing moves
    assert render(Progress(copying()), 40, 1).refresh is None  # no App: a still frame


def test_a_ratio_keeps_the_bar_it_always_had():
    assert render_to_string(Progress(0.5), 10, 1) == "━" * 5 + "─" * 5
    assert render_to_string(Progress(0.5, label=True), 15, 1) == "━" * 5 + "─" * 5 + "  50%"


def test_looks_draw_a_thin_line_or_segments():
    line = render(Progress(0.5, look="line"), 10, 1)
    assert "".join(line.chars) == "─" * 10 and line.styles[0] != line.styles[9]  # filled and empty colors
    segments = render(Progress(0.3, look="segments"), 10, 1)
    assert "".join(segments.chars) == "▌" * 10 and segments.styles[2] != segments.styles[3]
    assert render_to_string(Progress(0.5, look="segments", fill="■", empty="□"), 4, 1) == "■■□□"
    with pytest.raises(ValueError, match="look"):
        Progress(0.5, look="dots")  # ty: ignore[invalid-argument-type]


class Copy(Model):
    task: Task = Task("copy", total=4)


update = Update()


@update.key("+")
def step(m: Copy) -> Copy:
    return m.set(task=m.task.advance())


def view(m: Copy):
    return Progress(m.task, columns=("name", "bar", "count"))


def test_an_app_advances_a_task_and_the_row_follows():
    t = Tester(App(Copy(), update, view), (30, 1))
    t.press("+", "+", "+")
    assert t.model.task.done == 3 and t.screen().rstrip().endswith("3/4")


def test_no_tasks_draw_nothing():
    assert Progress(()).measure(40)[1] == 0 and render_to_string(Progress(()), 10, 1) == ""
