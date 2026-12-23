"""Explorer preview: built in a job and kept in the model, never read in view(); pipes are not opened and large
images are refused before they are decoded."""

import importlib
import os
import struct
import sys
import threading
import zlib
from pathlib import Path

import pytest

from tuitela import App, Bitmap, Image, Key
from tuitela.core.effects import Call
from tuitela.graphics.image import load_bitmap
from tuitela.render.node import render
from tuitela.testing import Tester

EXAMPLES = Path(__file__).parents[2] / "examples"
if str(EXAMPLES) not in sys.path:
    sys.path.insert(0, str(EXAMPLES))
preview = importlib.import_module("explorer.preview")
state = importlib.import_module("explorer.state")
explorer_update = importlib.import_module("explorer.update")
explorer_view = importlib.import_module("explorer.view")

BLOCK_WAIT = 2.0  # seconds a call may take before it counts as blocked
BURST = 20  # arrow keys read together, as one terminal read
needs_fifo = pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes need a POSIX system")


def png(width: int, height: int) -> bytes:
    """A black RGB PNG: tiny on disk however many pixels it has."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    lines = (b"\0" + b"\0" * (3 * width)) * height
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(lines, 9)) + chunk(b"IEND", b"")


def render_text(node) -> str:
    return "\n".join(render(node, 80, 4).lines())


def finishes(fn, *args):
    """fn(*args) in a thread: (True, result) when it returns within BLOCK_WAIT, (False, None) when it blocks."""
    out = []

    def call() -> None:
        out.append(fn(*args))

    thread = threading.Thread(target=call, daemon=True)
    thread.start()
    thread.join(BLOCK_WAIT)
    return (not thread.is_alive(), out[0] if out else None)


@pytest.fixture
def root(tmp_path):
    base = tmp_path / "root"
    base.mkdir()
    (base / "a.py").write_text("ALPHA = 1\n")
    (base / "b.py").write_text("BETA = 2\n")
    return base


def open_explorer(root: Path) -> Tester:
    return Tester(App(state.start(root), explorer_update.update, explorer_view.view), (120, 30), cmds=True)


def started(root: Path) -> Tester:
    return open_explorer(root).send(Call(explorer_update.previewed))  # what `init` starts in the app


def test_the_preview_is_built_by_a_job_and_kept_in_the_model(root, monkeypatch):
    t = open_explorer(root)
    assert "loading…" in t.screen() and t.model.preview is None
    t.send(Call(explorer_update.previewed))
    assert "ALPHA = 1" in t.screen() and t.model.preview is not None
    t.press("down")  # the tree's on_move starts the job for the new mark
    assert "BETA = 2" in t.screen()
    monkeypatch.setattr(explorer_update, "preview", None)  # drawing must not build a preview again
    assert "BETA = 2" in t.resize(*t.size).screen()


def test_a_result_for_an_entry_left_behind_is_dropped(root):
    t = started(root)
    old = t.model.previewed
    t.press("down")
    moved = t.model
    assert explorer_update.preview_built(moved, (old, preview.message("stale"))) is moved


def test_an_edited_file_gets_a_fresh_preview(root):
    t = started(root)
    (root / "a.py").write_text("ALPHA = 100\n")
    os.utime(root / "a.py", ns=(1, 1))  # a new change time even on coarse clocks
    assert t.model.preview_stale
    t.send(Call(explorer_update.edited, 0))  # back from $EDITOR
    assert "ALPHA = 100" in t.screen()


def test_the_preview_follows_a_change_made_by_another_program(root):
    first = started(root).model

    async def leave_it_idle(p) -> None:  # a real App: the Tester looks at the timers again at each tick
        (root / "a.py").write_text("ALPHA = 100\n")
        os.utime(root / "a.py", ns=(1, 1))
        await p.wait_for("ALPHA = 100", timeout=5)

    App(first, explorer_update.update, explorer_view.view).run(autopilot=leave_it_idle, headless=True, size=(100, 30))


def test_a_failed_preview_says_why(root, monkeypatch):
    def broken(*args):
        raise OSError("disk on fire")

    monkeypatch.setattr(explorer_update, "preview", broken)
    assert "no preview: OSError: disk on fire" in started(root).screen()


def many_files(root: Path) -> None:
    for i in range(BURST):
        (root / f"f{i:02}.py").write_text(f"# file f{i:02}\n")


def test_a_burst_of_arrow_keys_builds_one_frame(root, monkeypatch):
    many_files(root)
    built = []

    def counted(*args, **kwargs):
        built.append(1)
        return render(*args, **kwargs)

    monkeypatch.setattr("tuitela.core.draw.render", counted)
    t = Tester(App(state.start(root), explorer_update.update, explorer_view.view), (120, 30))
    built.clear()
    t.batch(*(Key("down") for _ in range(BURST)))
    assert t.model.tree.index == BURST
    assert len(built) == 1  # the frame after the burst: the preview job did not rebuild one per step


def test_the_preview_after_a_burst_is_the_final_row(root):
    many_files(root)
    t = started(root)
    t.batch(*(Key("down") for _ in range(BURST)))  # every job runs here; the older results are dropped
    assert t.model.tree.index == BURST and not t.model.preview_stale
    assert f"# file {t.model.path.stem}" in t.screen()


@needs_fifo
def test_a_named_pipe_is_never_opened(root):
    os.mkfifo(root / "pipe")
    os.mkfifo(root / "pipe.png")
    for name in ("pipe", "pipe.png"):
        done, node = finishes(preview.preview, root, root / name)
        assert done, f"preview of {name} blocked"
        assert "not a regular file" in render_text(node)
    done, node = finishes(preview.preview_key, root, "pipe")
    assert done and "not a regular file" in render_text(node)
    done, bitmap = finishes(load_bitmap, root / "pipe.png")
    assert done and "not a regular file" in bitmap


def test_large_images_are_refused_before_decoding(root, monkeypatch):
    (root / "huge.png").write_bytes(png(4000, 4000))  # 16 M pixels, a few KB on disk

    def no_decode(data):
        raise AssertionError("decoded")

    monkeypatch.setattr(preview, "decode_png", no_decode)
    assert "too large to preview" in render_text(preview.preview(root, root / "huge.png"))


def test_decoded_images_are_shrunk_before_they_reach_the_view(root):
    (root / "wide.png").write_bytes(png(preview.PREVIEW_SIDE * 2, 4))
    node = preview.preview(root, root / "wide.png")
    assert isinstance(node, Image) and isinstance(node.source, Bitmap)
    assert (node.source.width, node.source.height) == (preview.PREVIEW_SIDE, 2)


def test_the_finder_preview_does_not_decode_images(root, monkeypatch):
    (root / "dot.png").write_bytes(png(2, 2))
    monkeypatch.setattr(preview, "decode_png", None)
    assert "drawn when it is marked" in render_text(preview.preview_key(root, "dot.png"))
