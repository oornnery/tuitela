"""Regenerate every image in docs/images with tuitela itself: `uv run python scripts/shots.py`.

Each app runs headless in a `Tester`, is driven with keys, typing and clicks, and its frames are saved with
`to_svg`. An animated shot is a list of frames joined into one SVG that steps through them with CSS keyframes
(GitHub plays those in an `<img>`). The clock is frozen at noon, the theme is the default one and the data is made
up, so no host name, user name, home folder or time of day reaches an image. The stress shot's frame meter is the
one exception to "same files on every run": it shows the frame times measured while the script draws.

The chat shot needs the chat group: `uv run --group chat python scripts/shots.py`. Without it, it is skipped.
"""

from __future__ import annotations

import getpass
import io
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
sys.path[:0] = [str(ROOT), str(EXAMPLES)]  # the checkout's tuitela and the example packages (`monitor`, `editor`)

# ruff: noqa: E402  (the imports below need the path above)
import counter as counter_example
import stress as stress_example
import todo as todo_example
from editor import commands as editor_commands
from editor import keys as editor_keys
from editor import view as editor_view
from explorer import state as explorer_state
from explorer import update as explorer_update
from explorer import view as explorer_view
from monitor import probe
from monitor import state as monitor_state
from monitor import update as monitor_update
from monitor import view as monitor_view

try:  # the chat example needs the chat group
    from chat.ui import commands as chat_commands
    from chat.ui import update as chat_update
    from chat.ui import view as chat_view
    from chat.ui.state import Chat
except ImportError:
    chat_view = None

from tuitela import App, Logo, Model, demo
from tuitela.core.app import _ToastGone
from tuitela.render.buffer import diff
from tuitela.render.export import to_svg
from tuitela.testing import Tester

try:  # only to write the animated GIFs: `uv run --group docs python scripts/shots.py`
    from PIL import Image
except ImportError:
    Image = None
RSVG = shutil.which("rsvg-convert")  # librsvg: draws each frame's SVG as PNG

OUT = ROOT / "docs" / "images"
SIZE = (100, 30)
SMALL = (60, 15)  # the counter
MEDIUM = (80, 20)  # the todo list
WIDE = (120, 34)  # the dashboards: the monitor and the stress example
START = 1_000.0  # monotonic seconds when a shot starts
EPOCH = 1_767_268_800.0  # 2026-01-01 12:00:00 UTC: what `time.time()` reads at START
NOON = time.struct_time((2026, 1, 1, 12, 0, 0, 3, 1, 0))  # every local time (clocks, file dates, log lines)
STEP = 1.0  # seconds an animation frame stays on screen, unless the shot says otherwise
QUICK = 0.4  # a frame in a run of keys
LONG = 2.5  # a frame worth reading
MONITOR_SAMPLES = 40  # enough readings for the charts to have a shape
STRESS_FRAMES = 60  # one second of the stress example's 60 fps tick
BANNER_SIZE = (100, 14)
BANNER_SUBTITLE = "terminal UIs in pure Python"
BANNER_STEP = 2 / 12  # seconds per banner frame: every second frame of the Logo's 12 fps
BANNER_HOLD = 3.0  # seconds the finished banner stays before the loop starts again
INTRO_SECONDS = 7.0  # the chat logo is whole at 6.5 s (Logo.finish) and leaves 2 s later
GB = 1024**3


def private_words() -> tuple[str, ...]:
    """What must never appear in an image: home folders, the user and the host names."""
    return ("/home/", "/Users/", "C:\\Users", str(Path.home()), getpass.getuser(), socket.gethostname())


PRIVATE = private_words()


class Clock:
    """The clock every module reads while the shots run: it moves only when a shot moves it."""

    def __init__(self) -> None:
        self.now = START

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return EPOCH + self.now - START

    def reset(self) -> None:
        self.now = START


CLOCK = Clock()


def noon(_seconds: float | None = None) -> time.struct_time:
    return NOON


def freeze() -> None:
    """Every clock reads CLOCK and every local time is noon. `perf_counter` stays real: the frame meter."""
    time.monotonic = CLOCK.monotonic
    time.time = CLOCK.time
    time.localtime = noon


# ---------------------------------------------------------------- frames and files


def frame(t: Tester) -> str:
    return to_svg(t.app._last)


def save(name: str, svg: str) -> None:
    leaked = [word for word in PRIVATE if word and word in svg]
    if leaked:
        raise SystemExit(f"{name}: personal data in the image: {leaked}")
    path = OUT / name
    path.write_text(svg, encoding="utf-8")
    print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.0f} KB")


def png(svg: str) -> bytes:
    """One frame as PNG, drawn by rsvg-convert (librsvg): the text looks as it does in the SVG shots."""
    argv = [RSVG, "--format=png", "--zoom=1", "-"]  # fixed argv; the SVG goes through stdin
    done = subprocess.run(argv, input=svg.encode(), capture_output=True, check=True)  # noqa: S603
    return done.stdout


def save_gif(name: str, frames: list[tuple[str, float]]) -> None:
    if Image is None or RSVG is None:
        print(f"docs/images/{name}  skipped: needs Pillow (--group docs) and rsvg-convert")
        return
    leaked = [word for svg, _ in frames for word in PRIVATE if word and word in svg]
    if leaked:
        raise SystemExit(f"{name}: personal data in the image: {sorted(set(leaked))}")
    cache: dict[str, Image.Image] = {}
    images = [cache.setdefault(svg, Image.open(io.BytesIO(png(svg))).convert("RGB")) for svg, _ in frames]
    first, rest = images[0], images[1:]
    path = OUT / name
    first.save(path, save_all=True, append_images=rest, loop=0, optimize=True,
               duration=[round(seconds * 1000) for _, seconds in frames], disposal=1)
    print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.0f} KB")


@dataclass
class Reel:
    """The frames of an animated shot, each with the seconds it stays on screen."""

    tester: Tester
    frames: list[tuple[str, float]] = field(default_factory=list)

    def shot(self, seconds: float = STEP) -> Reel:
        """Keep the current screen for `seconds`; the App's clock moves on by as much."""
        svg = frame(self.tester)
        if self.frames and self.frames[-1][0] == svg:
            self.frames[-1] = (svg, self.frames[-1][1] + seconds)
        else:
            self.frames.append((svg, seconds))
        CLOCK.now += seconds
        return self

    def then(self, action: Callable[[Tester], object], seconds: float = STEP) -> Reel:
        action(self.tester)
        return self.shot(seconds)

    def save(self, name: str) -> None:
        """An animated GIF (`name` ends in .gif) made from the frames, so it plays everywhere."""
        save_gif(name, self.frames)


def press(*keys: str) -> Callable[[Tester], Tester]:
    def run(t: Tester) -> Tester:
        return t.press(*keys)

    return run


def typing(text: str) -> Callable[[Tester], Tester]:
    def run(t: Tester) -> Tester:
        return t.type(text)

    return run


def drop_toasts(t: Tester) -> Tester:
    """Toasts leave on a timer the Tester does not run: send what that timer would."""
    for toast in t.app._toasts:
        t.send(_ToastGone(toast.id))
    return t


def start(app: App, size: tuple[int, int] = SIZE, *, cmds: bool = False) -> Tester:
    CLOCK.reset()
    return Tester(app, size, cmds=cmds)


# ---------------------------------------------------------------- the demo


def section(name: str) -> int:
    return next(i for i, p in enumerate(demo.PAGES) if p.name == name)


def gallery(page: str = "Text") -> Tester:
    model = demo.Demo().go(section(page))
    return start(App(model, demo.update, demo.view, hover=True, confirm_quit=demo.app.quit_question))


def demo_pages() -> None:
    for page, name in (("Text", "text"), ("Layout", "layout"), ("Form", "form"), ("Table", "table"),
                       ("Graphics", "graphics"), ("Dashboard", "dashboard")):
        save(f"demo-{name}.svg", frame(gallery(page)))
    charts = gallery("Charts").tick().tick().tick()
    save("demo-charts.svg", frame(charts))
    dialog = gallery("Dialogs").press(demo.app.FOCUS_KEY, "c")
    save("demo-dialog.svg", frame(dialog))


def demo_reel() -> None:
    reel = Reel(gallery("Text")).shot(LONG)
    for _ in range(5):  # down the menu to Form, a page at a time
        reel.then(press("down"), QUICK)
    reel.then(press("enter")).then(typing("Ada"), QUICK).then(typing(" Lovelace")).then(press("tab"), LONG)
    reel.then(press("esc"), QUICK).then(press("ctrl+p")).then(typing("dialogs"), STEP).then(press("enter"))
    reel.then(press("enter"), QUICK).then(press("c"), LONG).then(press("left")).then(press("enter"), LONG)
    reel.save("demo.gif")


# ---------------------------------------------------------------- the examples


def counter() -> None:
    app = App(counter_example.Counter(), {"+": counter_example.inc, "-": counter_example.dec}, counter_example.view)
    save("counter.svg", frame(start(app, SMALL).press("+", "+", "+")))


def todo_app() -> Tester:
    return start(App(todo_example.Todos(), todo_example.update, todo_example.view), MEDIUM)


def todo() -> None:
    t = todo_app().click("draft").type("buy milk").press("enter")
    save("todo.svg", frame(drop_toasts(t).press("tab")))


def todo_reel() -> None:
    reel = Reel(todo_app()).shot(LONG)
    reel.then(press("tab"), QUICK)
    for word in ("buy ", "milk ", "and ", "bread"):
        reel.then(typing(word), QUICK)
    reel.then(press("enter"), LONG).then(drop_toasts, QUICK).then(press("tab"), QUICK)
    reel.then(press("up"), QUICK).then(press("up"), QUICK).then(press("enter"), LONG)
    reel.then(press("c"), LONG).then(press("left")).then(press("enter"), LONG)
    reel.save("todo-demo.gif")


def fixed_load() -> tuple[float, float, float]:
    return 1.24, 0.98, 0.71


def fixed_mounts() -> tuple[probe.Mount, ...]:
    return (probe.Mount("/", 182 * GB, 476 * GB),)


def monitor() -> None:
    """The simulated readings (`fake_sample`), with a made-up load and disk instead of this machine's."""
    probe.load_average = fixed_load
    probe.root_mount = fixed_mounts
    t = start(App(monitor_state.Monitor(), monitor_update.update, monitor_view.view), WIDE)
    for _ in range(MONITOR_SAMPLES):
        CLOCK.now += 1
        t.send(probe.fake_sample())
    save("monitor.svg", frame(t))


def explorer() -> None:
    first, preview = explorer_update.previewed(explorer_state.start(EXAMPLES))
    t = start(App(first, explorer_update.update, explorer_view.view, init=preview), cmds=True)
    t.press("down", "down", "down", "down", "right", "down", "down", "down", "down")
    save("explorer.svg", frame(t))


def editor_app() -> Tester:
    """The editor on the examples folder (its name, not the checkout's, shows in the header)."""
    model, init = editor_commands.start(EXAMPLES, "counter.py")
    return start(App(model, editor_keys.update, editor_view.view, init=init, quit_keys=()), cmds=True)


def editor() -> None:
    save("editor.svg", frame(editor_app().press("ctrl+b")))


def editor_reel() -> None:
    reel = Reel(editor_app()).shot(LONG)
    reel.then(press("j", "j", "j", "j", "j"), QUICK).then(press("w"), QUICK).then(press("c", "w"), QUICK)
    reel.then(typing("Clicks"), STEP).then(press("esc"), LONG)
    reel.then(press("ctrl+b"), LONG).then(press("ctrl+b"), QUICK)
    reel.then(typing(":%s/Counter/Clicks/g"), STEP).then(press("enter"), LONG)
    reel.save("editor-demo.gif")


def stress() -> None:
    """A second of the 60 fps tick, each frame fed to the meter as the App's loop does."""
    model = stress_example.Stress()
    for batch in range(6):
        model = stress_example.got_lines(model, (batch * 8, 8))
    t = start(App(model, stress_example.update, stress_example.view, meter=True), WIDE)
    meter, before = t.app._meter, t.app._last
    for _ in range(STRESS_FRAMES):
        CLOCK.now += 1 / stress_example.FPS
        t.tick()
        meter.frame(1, len(diff(before, t.app._last).encode()))
        before = t.app._last
    save("stress.svg", frame(t.resize(*WIDE)))  # one more frame: the meter's line shows the second it measured


def chat() -> None:
    """The chat's opening logo, with a made-up folder and branch."""
    if chat_view is None:
        print("docs/images/chat.svg  skipped: run with --group chat")
        return
    chat_view.ROOT, chat_view.BRANCH = Path("/work/project"), "main"
    app = App(Chat(intro=True), chat_update.update, chat_view.view, quit_keys=("ctrl+c",),
              confirm_quit=chat_commands.exit_question)
    t = start(app)
    CLOCK.now += INTRO_SECONDS
    save("chat.svg", frame(t.resize(*SIZE)))


class Banner(Model):
    pass


def banner_view(_m: Banner) -> Logo:
    return Logo("tuitela", subtitle=BANNER_SUBTITLE, rain=True, grow=1)


def banner() -> None:
    """The README banner: the name drawn pixel by pixel over rain, then the subtitle decodes, as in the chat."""
    reel = Reel(start(App(Banner(), banner_view), BANNER_SIZE))
    frames = int(Logo.finish(BANNER_SUBTITLE) / 12 / BANNER_STEP) + 1
    for _ in range(frames):
        reel.then(redraw, BANNER_STEP)
    for _ in range(int(BANNER_HOLD / (2 * BANNER_STEP))):  # the rain keeps falling behind the finished word
        reel.then(redraw, 2 * BANNER_STEP)
    reel.save("banner.gif")


def redraw(t: Tester) -> Tester:
    """A new frame at the clock's current time (the Logo animates itself from the clock)."""
    return t.resize(*BANNER_SIZE)


SHOTS = (banner, demo_pages, demo_reel, counter, todo, todo_reel, monitor, explorer, editor, editor_reel, stress, chat)


def main() -> None:
    freeze()
    OUT.mkdir(parents=True, exist_ok=True)
    for shot in SHOTS:
        shot()


if __name__ == "__main__":
    main()
