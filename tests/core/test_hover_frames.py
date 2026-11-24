"""App(hover=True): a mouse move draws a frame only when something on screen follows the pointer."""

from tuitela import App, Clickable, Model, Text, Tooltip, col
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
    built, _ = moved(lambda m: col(Text("a long view"), Text("that ignores the mouse")),
                     [MouseMove(x, 1) for x in range(MOVES)])
    assert built == []


def test_a_tooltip_follows_the_pointer():
    view = lambda m: col(Tooltip(Text("save"), "writes the file"), Text("rest"))  # noqa: E731
    built, screens = moved(view, [MouseMove(1, 0), MouseMove(1, 3), MouseMove(2, 3)])
    assert "writes the file" in screens[0] and "writes the file" not in screens[1]
    assert len(built) == len(screens)  # the frame read the pointer: each move draws again


def test_a_clickable_tip_shows_and_hides_without_drawing_for_moves_elsewhere():
    view = lambda m: col(Clickable(Text("copy"), on_click=lambda m: m, tip="copies it"), Text("rest"))  # noqa: E731
    built, screens = moved(view, [MouseMove(1, 0), MouseMove(5, 2), MouseMove(6, 2)])
    assert "copies it" in screens[0] and "copies it" not in screens[1]
    assert len(built) == 2  # over the target, then off it; the last move changes nothing
