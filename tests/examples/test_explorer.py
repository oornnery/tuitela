"""Explorer example: on-demand folders, expand/collapse all, search across closed folders and the finder."""

import importlib.util
import sys
from pathlib import Path

import pytest

from tuitela import App, Click, Press
from tuitela.testing import Tester

EXAMPLE = Path(__file__).parents[2] / "examples" / "explorer.py"


def load():
    spec = importlib.util.spec_from_file_location("example_explorer_full", EXAMPLE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def explorer(tmp_path, monkeypatch):
    (tmp_path / "src" / "deep" / "deeper").mkdir(parents=True)
    (tmp_path / "src" / "main.py").write_text("print('hi')\n")
    (tmp_path / "src" / "deep" / "deeper" / "needle.py").write_text("NEEDLE = 1\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("# Guide\n")
    (tmp_path / "README.md").write_text("# Title\n")
    (tmp_path / ".hidden").write_text("secret\n")
    e = load()
    monkeypatch.setattr(e, "ROOT", tmp_path)
    return e, Tester(App(e.start(), e.update, e.view), (140, 30), cmds=True)


def tree_text(t: Tester) -> str:
    return t.screen().split("files")[1]


def test_folders_load_on_demand(explorer):
    e, t = explorer
    roots = e.children(e.ROOT)
    assert [r.label for r in roots] == ["docs/", "src/", "README.md"] and roots[0].load is not None
    assert "guide.md" not in t.screen() and ".hidden" not in t.screen()
    t.press("enter")
    assert "guide.md" in t.screen()


def test_expand_all_and_collapse_all(explorer):
    _, t = explorer
    t.press("+")
    assert {"src", "src/deep", "src/deep/deeper", "docs"} <= t.model.tree.expanded and "needle.py" in t.screen()
    t.press("-")
    assert t.model.tree.expanded == frozenset() and "main.py" not in t.screen()


def test_expand_all_stops_at_the_limit(explorer, monkeypatch):
    e, t = explorer
    monkeypatch.setattr(e, "EXPAND_LIMIT", 2)
    t.press("+")
    assert len(t.model.tree.expanded) == 2


def test_search_opens_closed_folders_and_clearing_restores(explorer):
    _, t = explorer
    t.press("enter")  # docs open before the search
    t.press("/").type("needle")
    assert "needle.py" in tree_text(t) and "main.py" not in tree_text(t) and "README" not in tree_text(t)
    assert {"src", "src/deep", "src/deep/deeper"} <= t.model.tree.expanded
    t.press("esc")
    assert t.model.tree.expanded == frozenset({"docs"}) and "README.md" in tree_text(t)


def test_finder_builds_the_index_in_the_background_and_reveals_the_pick(explorer):
    _, t = explorer
    t.press("ctrl+f")
    assert t.model.files == ("README.md", "docs/guide.md", "src/main.py", "src/deep/deeper/needle.py")
    assert t.dialog is not None and "4/4" in t.screen()
    t.type("ndl")
    assert "NEEDLE = 1" in t.screen()  # the preview of the marked file
    t.press("enter")
    assert t.dialog is None and t.model.tree.current.key == "src/deep/deeper/needle.py"
    assert "NEEDLE" in t.screen()


def test_mouse_wheel_clicks_crumbs_and_footer_buttons(explorer):
    _, t = explorer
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


def test_the_preview_scrolls_with_the_wheel_and_each_file_starts_at_the_top(explorer):
    e, t = explorer
    (e.ROOT / "docs" / "long.txt").write_text("\n".join(f"line {i}" for i in range(100)))
    t.press("enter", "down")
    assert t.model.tree.current.key == "docs/guide.md"
    t.press("down")
    assert "line 0" in t.screen()
    t.scroll(5, ("preview", str(e.ROOT / "docs" / "long.txt")))
    assert "line 0" not in t.screen()
    t.press("up")
    assert "Guide" in t.screen()  # each file has its own scroll
