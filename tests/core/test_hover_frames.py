"""App(hover=True): a mouse move draws a frame only when something on screen follows the pointer."""

from tuitela import App, Clickable, Col, Model, Text, Tooltip
from tuitela.core.keys import MouseMove

MOVES = 10


class Blank(Model):
    n: int = 0


def count_frames(app: App) -> list:
    built = []
    frame = app.frame

    def counted(size):
        built.append(size)
        return frame(size)

    app.frame = counted
    return built


def moved(view, moves) -> tuple[list, list[str]]:
    """Frames built for `moves`, and the screen after each one."""
    app = App(Blank(), view, hover=True)
    built = count_frames(app)
    screens = []

    async def script(pilot):
        await pilot.pause()
        built.clear()
        for move in moves:
            await pilot.send(move)
            screens.append(pilot.screen())

    app.run(autopilot=script, headless=True, size=(30, 4))
    return built, screens


def test_mouse_moves_over_a_view_that_does_not_follow_the_pointer_draw_nothing():
    built, _ = moved(lambda m: Col(Text("a long view"), Text("that ignores the mouse")),
                     [MouseMove(x, 1) for x in range(MOVES)])
    assert built == []


def test_a_tooltip_follows_the_pointer():
    view = lambda m: Col(Tooltip(Text("save"), "writes the file"), Text("rest"))  # noqa: E731
    built, screens = moved(view, [MouseMove(1, 0), MouseMove(1, 3), MouseMove(2, 3)])
    assert "writes the file" in screens[0] and "writes the file" not in screens[1]
    assert len(built) == 2  # entering and leaving draw; the last move stays outside


def test_a_clickable_tip_shows_and_hides_without_drawing_for_moves_elsewhere():
    view = lambda m: Col(Clickable(Text("copy"), on_click=lambda m: m, tip="copies it"), Text("rest"))  # noqa: E731
    built, screens = moved(view, [MouseMove(1, 0), MouseMove(5, 2), MouseMove(6, 2)])
    assert "copies it" in screens[0] and "copies it" not in screens[1]
    assert len(built) == 2  # over the target, then off it; the last move changes nothing


TOOLTIP = lambda m: Col(Tooltip(Text("save"), "writes the file"), Text("rest"))  # noqa: E731


def test_a_tooltip_draws_nothing_for_moves_outside_it():
    built, _ = moved(TOOLTIP, [MouseMove(x, 3) for x in range(20)])
    assert built == []


def test_a_tooltip_draws_nothing_for_moves_inside_it():
    built, _ = moved(TOOLTIP, [MouseMove(x % 4, 0) for x in range(20)])
    assert len(built) == 1  # the first move enters it


def test_a_tooltip_draws_only_when_the_pointer_enters_and_leaves():
    built, screens = moved(TOOLTIP, [MouseMove(1, 0)] + [MouseMove(x, 3) for x in range(19)])
    assert len(built) == 2 and "writes the file" in screens[0] and "writes the file" not in screens[-1]
