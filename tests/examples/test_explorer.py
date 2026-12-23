"""Explorer example: the tree, search and finder, previews, bookmarks, sizes and the guarded file changes."""

import importlib
import struct
import sys
import zlib
from pathlib import Path

import pytest

from tuitela import App, Click, render_to_string
from tuitela.core.effects import Call
from tuitela.core.keys import Press
from tuitela.testing import Tester

EXAMPLES = Path(__file__).parents[2] / "examples"
if str(EXAMPLES) not in sys.path:
    sys.path.insert(0, str(EXAMPLES))
files = importlib.import_module("explorer.files")
preview = importlib.import_module("explorer.preview")
state = importlib.import_module("explorer.state")
explorer_update = importlib.import_module("explorer.update")
explorer_view = importlib.import_module("explorer.view")


@pytest.fixture
def root(tmp_path):
    base = tmp_path / "root"
    (base / "src" / "deep" / "deeper").mkdir(parents=True)
    # newline="\n": the tests check sizes in bytes, and Windows would write "\r\n"
    (base / "src" / "main.py").write_text("print('hi')\n", newline="\n")
    (base / "src" / "deep" / "deeper" / "needle.py").write_text("NEEDLE = 1\n", newline="\n")
    (base / "docs").mkdir()
    (base / "docs" / "guide.md").write_text("# Guide\n", newline="\n")
    (base / "README.md").write_text("# Title\n", newline="\n")
    (base / ".hidden").write_text("secret\n", newline="\n")
    return base


def open_explorer(root: Path, width: int = 140) -> Tester:
    t = Tester(App(state.start(root), explorer_update.update, explorer_view.view), (width, 30), cmds=True)
    return t.send(Call(explorer_update.previewed))  # what `init` starts in the app


@pytest.fixture
def t(root):
    return open_explorer(root)


def tree_text(t: Tester) -> str:
    return t.screen().split("files")[1]


def mark(t: Tester, key: str) -> Tester:
    """List the tree again (the test may have added files) and mark `key`, as the finder does (with its preview)."""
    t.app.model = state.relisted(t.model)
    return t.send(Call(explorer_update.reveal, key))


# ---------------------------------------------------------------- tree


def test_folders_load_on_demand_and_hidden_entries_toggle(root, t):
    roots = state.Lister(root).children(root)
    assert [r.label for r in roots] == ["docs/", "src/", "README.md"] and roots[0].load is not None
    assert "guide.md" not in t.screen() and ".hidden" not in t.screen()
    t.press("enter")
    assert "guide.md" in t.screen()
    t.press(".")
    assert ".hidden" in tree_text(t) and "hidden shown" in t.screen() and "guide.md" in t.screen()  # docs still open
    t.press(".")
    assert ".hidden" not in tree_text(t)


def test_expand_all_and_collapse_all(t, monkeypatch):
    t.press("+")
    assert {"src", "src/deep", "src/deep/deeper", "docs"} <= t.model.tree.expanded and "needle.py" in t.screen()
    t.press("-")
    assert t.model.tree.expanded == frozenset() and "main.py" not in t.screen()
    monkeypatch.setattr(explorer_update, "EXPAND_LIMIT", 2)
    t.press("+")
    assert len(t.model.tree.expanded) == 2


def test_sort_modes_keep_folders_first(root, t):
    (root / "big.txt").write_text("x" * 5000)
    t.press("o")  # by size
    assert t.model.tree.current.key == "docs" and "by size" in t.screen()
    labels = [r.node.label for r in t.model.tree.rows]
    assert labels[:2] == ["docs/", "src/"] and labels[2] == "big.txt"
    t.press("o", "o", "o")
    assert "by name" in t.screen()


def test_search_opens_closed_folders_and_clearing_restores(t):
    t.press("enter")  # docs open before the search
    t.press("/").type("needle")
    assert "needle.py" in tree_text(t) and "main.py" not in tree_text(t) and "README" not in tree_text(t)
    assert {"src", "src/deep", "src/deep/deeper"} <= t.model.tree.expanded
    t.press("esc")
    assert t.model.tree.expanded == frozenset({"docs"}) and "README.md" in tree_text(t)


def test_finder_builds_the_index_in_the_background_and_reveals_the_pick(t):
    t.press("ctrl+f")
    assert t.model.files == ("README.md", "docs/guide.md", "src/main.py", "src/deep/deeper/needle.py")
    assert t.dialog is not None and "4/4" in t.screen()
    t.type("ndl")
    assert "NEEDLE = 1" in t.screen()  # the preview of the marked file
    t.press("enter")
    assert t.dialog is None and t.model.tree.current.key == "src/deep/deeper/needle.py"
    assert "NEEDLE" in t.screen()


def test_mouse_wheel_clicks_crumbs_and_footer_buttons(t):
    t.scroll(1, ("files", 0))
    assert t.model.tree.index == 1
    t.click(("files", 0))
    assert t.model.tree.index == 0 and not t.model.tree.expanded  # a click on another row marks it
    t.click(("files", 1)).click(("files", 1))  # mark, then open
    assert "src" in t.model.tree.expanded
    t.press("down", "down")
    assert t.model.tree.current.key == "src/main.py"
    crumbs = next(rect for target, rect in t.app._last.regions if isinstance(target, tuple) and target[1:] == (1,)
                  and target[0] != "files")
    t.send(Click(crumbs.x, crumbs.y))
    assert t.model.tree.current.key == "src"  # the crumb marks that folder
    t.click(Press("+"))
    assert "src/deep/deeper" in t.model.tree.expanded
    t.click(Press("/"))
    assert t.model.searching and t.focus == ("query",)


def test_bookmarks_and_copying_the_path(root, t):
    mark(t, "src/main.py").press("b")
    assert t.model.bookmarks == ("src/main.py",) and "★ bookmarked" in t.screen()
    t.press("c")
    assert t.app.copied == str(root / "src" / "main.py")
    t.press("-", "'")
    assert t.dialog is not None and "src/main.py" in t.screen()
    t.press("enter")
    assert t.model.tree.current.key == "src/main.py"
    t.press("b")
    assert t.model.bookmarks == ()


# ---------------------------------------------------------------- preview and info


# 2x2: a red row over a blue one (tests/graphics/test_gif.py builds GIFs like it)
TINY_GIF = (b"GIF89a\x02\x00\x02\x00\x81\x00\x00\xff\x00\x00\x00\xff\x00\x00\x00\xff\xff\xff\xff"
            b",\x00\x00\x00\x00\x02\x00\x02\x00\x00\x02\x03\x04$\x05\x00;")


def png(width: int, height: int, rgb: bytes) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    lines = b"".join(b"\0" + rgb[y * width * 3 : (y + 1) * width * 3] for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(lines)) + chunk(b"IEND", b"")


def test_moving_the_mark_builds_the_preview_with_no_timer(t):
    assert explorer_update.update.timers(t.model) == []  # nothing polls for the mark
    first = t.model.previewed
    t.press("down")
    assert t.model.previewed != first and t.model.preview is not None and not t.model.preview_stale


def test_images_are_drawn_and_other_formats_show_their_size(root, t):
    red, blue = b"\xff\0\0" * 2, b"\0\0\xff" * 2  # two rows of two pixels: one cell row of "▀"
    (root / "dot.png").write_bytes(png(2, 2, red + blue))
    (root / "dot.ppm").write_bytes(b"P6 2 2 255\n" + red + blue)
    (root / "photo.jpg").write_bytes(b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08\x00\x20\x00\x40" + b"\0" * 9)
    (root / "dot.gif").write_bytes(TINY_GIF)
    (root / "huge.gif").write_bytes(TINY_GIF[:6] + struct.pack("<HH", 4000, 4000) + TINY_GIF[10:])
    for key in ("dot.png", "dot.ppm", "dot.gif"):
        assert "▀▀" in mark(t, key).screen()
    assert "JPEG image · 64 × 32 pixels" in mark(t, "photo.jpg").screen()
    assert "image too large to preview here" in mark(t, "huge.gif").screen()  # the header alone says so


def test_markdown_code_and_hex_previews(root, t):
    assert "Title" in mark(t, "README.md").screen() and "# Title" not in t.screen()
    assert "1  print('hi')" in mark(t, "src/main.py").screen()
    (root / "blob.bin").write_bytes(b"AB\0\x01" * 8)
    screen = mark(t, "blob.bin").screen()
    assert "00000000  41 42 00 01" in screen and "│AB..AB..AB..AB..│" in screen


def test_info_line_and_folder_size_measured_in_a_job(root, t):
    screen = mark(t, "README.md").screen()
    assert "file  8 B  -rw" in screen
    mark(t, "src").press("S")
    assert t.model.sizing is None and t.model.size_of("src") == len("print('hi')\n") + len("NEEDLE = 1\n")
    assert "folder  23 B" in t.screen()
    keys = explorer_update.update.bindings(mark(t, "README.md").model)
    assert ("S", "measure the folder") not in keys  # folders only


def test_the_date_and_the_keys_that_matter_show_at_60_columns(root):
    t = mark(open_explorer(root, 60), "src/main.py")
    screen, info = t.screen(), files.info(t.model.path)
    assert info is not None and info.modified in screen and "/ search" in screen
    assert screen.rstrip().endswith("? help · q quit")
    t.press("/")
    assert "enter keep the results · esc clear" in t.screen()


def test_folder_summaries_count_and_say_what_is_wrong(root, monkeypatch):
    def summary(path: Path) -> str:
        return render_to_string(preview.folder_summary(path, False), 80, 1)

    assert "folder with 1 folder and 1 file" in summary(root / "src")
    monkeypatch.setattr(preview, "MAX_ENTRIES", 1)
    assert "the tree lists the first 1" in summary(root / "src")
    assert "could not read it: No such file" in summary(root / "nowhere")  # not "empty folder"


def test_an_empty_folder_and_a_search_with_no_match_say_so(tmp_path):
    t = open_explorer(tmp_path)
    assert "empty: n adds a file" in t.screen()
    t.press("n").type("first.txt").press("enter")
    t.press("/").type("zzz")
    assert "no file matches" in t.screen()


def test_f5_shows_what_another_program_changed(root, t):
    mark(t, "src")
    (root / "added.txt").write_text("x")
    assert "added.txt" not in t.screen()
    t.press("f5")
    assert "added.txt" in t.screen() and t.model.tree.current.key == "src"


def test_reading_the_folders_again_keeps_a_search_working(root, t):
    t.press("/").type("nee")
    (root / "needless.txt").write_text("x")
    t.press("f5")
    assert "needless.txt" in tree_text(t) and t.model.files is not None
    t.press("enter", "down", "down", "down")
    marked = t.model.tree.current.key
    t.press("f5")
    assert t.model.shown is not None and t.model.tree.current.key == marked == "src/deep/deeper/needle.py"
    t.press("/").type("dle.")
    assert "needle.py" in tree_text(t) and "needless.txt" not in tree_text(t)


def tree_columns(t: Tester) -> int:
    return t.screen().split("\n")[0].index("┐") + 1


def test_layout_follows_the_width(root):
    narrow, wide = open_explorer(root, 70), open_explorer(root, 160)
    assert tree_columns(narrow) == explorer_view.TREE_MIN and tree_columns(wide) == explorer_view.TREE_MAX
    assert "README.md" in narrow.screen()


# ---------------------------------------------------------------- changes on disk


def test_create_a_file_and_a_folder_and_refuse_bad_names(root, t):
    mark(t, "src/main.py").press("n")
    assert t.dialog is not None and "New entry in src/" in t.screen()
    t.type("new.txt").press("enter")
    assert (root / "src" / "new.txt").is_file() and t.model.tree.current.key == "src/new.txt"
    t.press("n").type("pkg/").press("enter")
    assert (root / "src" / "pkg").is_dir()
    t.press("n").type("../escape").press("enter")
    assert "not a valid name" in t.toasts[-1] and not (root / "escape").exists()
    mark(t, "src/main.py").press("n").type("new.txt").press("enter")
    assert "new.txt already exists" in t.toasts[-1]  # never replaces a file


def test_rename_refuses_to_overwrite(root, t):
    mark(t, "README.md").press("r")
    assert "Rename README.md to" in t.screen()
    t.press("ctrl+u").type("INTRO.md").press("enter")
    assert (root / "INTRO.md").is_file() and not (root / "README.md").exists()
    assert t.model.tree.current.key == "INTRO.md"
    (root / "other.md").write_text("x")
    t.press("r", "ctrl+u").type("other.md").press("enter")
    assert "already exists" in t.toasts[-1] and (root / "INTRO.md").is_file()


def test_delete_asks_first_and_removes_folders_whole(root, t):
    mark(t, "src").press("d")
    assert "Delete the folder src and everything in it?" in t.screen()
    t.press("esc")
    assert (root / "src").is_dir()
    t.press("d", "y")
    assert not (root / "src").exists() and "src deleted" in t.toasts[-1] and "src/" not in tree_text(t)


def test_links_are_never_followed_out_of_the_root(root, tmp_path, t):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("precious")
    (root / "door").symlink_to(outside)
    t.press(".", ".")  # list again
    door = next(r.node for r in t.model.tree.rows if r.node.key == "door")
    assert door.label == "door@" and not door.expandable
    assert "not followed" in mark(t, "door").screen() and "→ " in t.screen()
    t.press("d", "y")
    assert not (root / "door").exists() and (outside / "keep.txt").read_text() == "precious"


def test_changes_outside_the_root_are_refused(root, tmp_path):
    with pytest.raises(ValueError, match="outside"):
        files.delete(root, root)
    with pytest.raises(ValueError, match="outside"):
        files.delete(root, tmp_path / "elsewhere")
    with pytest.raises(ValueError, match="not a valid name"):
        files.rename(root, root / "README.md", "a/b")
    (root / "door").symlink_to(tmp_path)
    with pytest.raises(ValueError, match="outside"):
        files.create(root, root / "door", "planted.txt")



def test_e_opens_the_marked_file_in_the_editor(t, monkeypatch):
    monkeypatch.setenv("EDITOR", "nano -w")
    t.press("end")
    assert t.model.on_file
    _, cmd = explorer_update.edit(t.model)
    assert cmd.argv == ("nano", "-w", str(t.model.path))
    t.press("e")  # headless: nothing runs, the explorer goes on
    assert t.running


def test_an_svg_is_drawn_as_a_picture(tmp_path):
    from tuitela import Image

    (tmp_path / "dot.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 4"><circle cx="2" '
                                      'cy="2" r="2" fill="red"/></svg>')
    assert isinstance(preview.preview(tmp_path, tmp_path / "dot.svg"), Image)
