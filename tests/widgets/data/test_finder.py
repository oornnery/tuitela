"""Fuzzy finder: scoring, incremental filtering, keys and clicks, the widget and the dialog."""

import random
from collections.abc import Sequence

from tuitela import App, Key, Model, Scroll, Text, Update, render_to_string
from tuitela.demo.pages.data.finder import PAGE
from tuitela.testing import Tester
from tuitela.widgets.data import finder as finder_module
from tuitela.widgets.data.finder import Finder, FinderState, find, fuzzy_match, rank

PATHS = ("src/app.py", "src/finder.py", "tests/test_finder.py", "README.md", "docs/fonts/index.md")


def texts(state: FinderState) -> list[str]:
    return [state.text(i) for i in state.matches]


def matched(query: str, text: str) -> tuple[int, Sequence[int]]:
    """The score and the positions of a text the test knows matches."""
    found = fuzzy_match(query, text)
    assert found is not None
    return found


def test_match_needs_letters_in_order_and_returns_positions():
    assert matched("fnd", "tuitela/widgets/finder.py")[1] == [16, 18, 19]
    assert fuzzy_match("dnf", "finder") is None
    assert fuzzy_match("", "anything") == (0, ())
    assert list(matched("FIND", "src/finder.py")[1]) == [4, 5, 6, 7]  # case does not matter


def test_score_prefers_consecutive_word_starts_and_shorter_texts():
    def score(q: str, t: str) -> int:
        return matched(q, t)[0]

    assert score("find", "finder.py") > score("find", "f_i_n_d.py")  # consecutive letters
    assert score("ap", "src/app.py") > score("ap", "src/map.py")  # start of a path segment
    assert score("tf", "test_finder") > score("tf", "testfinder")  # start of a word
    assert score("app", "app.py") > score("app", "lib/deep/folder/app.py")  # shorter wins


def test_empty_query_keeps_original_order_and_typing_ranks():
    s = FinderState(PATHS)
    assert texts(s) == list(PATHS)
    s = s.handle(Key("f")).handle(Key("i")).handle(Key("n"))
    assert texts(s)[:2] == ["src/finder.py", "tests/test_finder.py"] and "README.md" not in texts(s)
    assert s.query.value == "fin" and s.index == 0


def test_backspace_uses_the_cache_and_longer_queries_filter_previous_results():
    s = FinderState(PATHS).search("fi")
    narrowed = s.handle(Key("n"))
    assert set(narrowed.matches) <= set(s.matches)
    back = narrowed.handle(Key("backspace"))
    assert back.matches is s.matches  # the same tuple: it came from the cache


def test_rank_filters_only_the_given_candidates():
    names = ("alpha", "beta", "alphabet")
    assert rank("al", names, names, (1, 2)) == (2,)


def test_moves_pages_and_wraps_nothing():
    s = FinderState(tuple(f"item {i}" for i in range(30)))
    assert s.handle(Key("down")).handle(Key("ctrl+n")).index == 2
    assert s.handle(Key("pgdn")).handle(Key("ctrl+p")).index == 9
    assert s.handle(Key("up")).index == 0
    assert s.handle(Key("pgdn")).handle(Key("pgdn")).handle(Key("pgdn")).index == 29


def test_pairs_give_their_value_and_the_wheel_moves():
    s = FinderState((("Open file", "open"), ("Quit", "quit"))).search("qu")
    assert s.marked == "quit" and FinderState(()).marked is None
    assert FinderState(PATHS).handle(Scroll(0, 0, 2)).index == 2


def test_tolerates_any_message():
    s = FinderState(PATHS)
    assert not s.handles(object()) and s.handle(object()) is s
    assert not s.handles(Key("esc")) and not s.handles(Key("enter"))


def test_with_items_keeps_the_query():
    s = FinderState(("a.py",)).search("py").with_items(PATHS)
    assert s.query.value == "py" and "src/app.py" in texts(s)


def test_widget_shows_counter_highlights_and_preview():
    s = FinderState(PATHS).search("fin")
    out = render_to_string(Finder(s, preview=lambda v: Text(f"preview of {v}")), 70, 8)
    assert "3/5" in out and "src/finder.py" in out and "preview of src/finder.py" in out
    stacked = render_to_string(Finder(s, preview=lambda v: Text(f"P:{v}"), side=False), 40, 10)
    assert stacked.index("tests/test_finder.py") < stacked.index("P:src/finder.py")
    assert "nothing found" in render_to_string(Finder(s.search("zzz")), 40, 4)


def test_widget_draws_only_visible_rows_with_click_targets():
    s = FinderState(tuple(f"file{i}.txt" for i in range(1000))).move(500)
    app = App(Model(), Update(), lambda m: Finder(s, height=6, id="f"))
    t = Tester(app, (40, 6))
    rows = [target for target, _ in t.app._last.regions if isinstance(target, tuple) and target[0] == "f"]
    assert len(rows) == 5 and ("f", 500) in rows and "file500.txt" in t.screen()


class Files(Model):
    files: FinderState = FinderState(PATHS)
    opened: str = ""


def opened(m: Files, value: str) -> Files:
    return m.set(opened=value)


def test_app_types_moves_and_picks():
    t = Tester(App(Files(), Update(), lambda m: Finder(m.files, on_pick=opened, id="files")), (60, 10))
    t.type("test").press("enter")
    assert t.model.opened == "tests/test_finder.py"
    t.press("ctrl+u", "down")
    t.click(("files", 3)).click(("files", 3))  # the first click marks the row, the second picks it
    assert t.model.opened == "README.md"


def test_find_dialog_calls_on_pick_or_on_cancel():
    update = Update()
    got = []

    def picked(m, value):
        got.append(value)
        return m

    def cancelled(m):
        got.append(None)
        return m

    @update.key("ctrl+f")
    def open_finder(m):
        return m, find(PATHS, on_pick=picked, on_cancel=cancelled, preview=Text, title="Files")

    t = Tester(App(Model(), update, lambda m: Text("main")), (100, 30))
    t.press("ctrl+f")
    assert "Files" in t.screen() and "5/5" in t.screen()
    t.type("readme").press("enter")
    assert got[-1] == "README.md" and t.dialog is None
    t.press("ctrl+f", "esc")
    assert got[-1] is None
    t.press("ctrl+f").click(("finder", 1)).click(("finder", 1))
    assert got[-1] == "src/finder.py"


def test_fifty_thousand_paths_filter_incrementally(monkeypatch):
    """Each letter scores only the previous results, and a query seen before is not scored again (work, not wall
    time: a timing bound fails on a loaded machine)."""
    rnd = random.Random(7)
    words = ("src", "lib", "tuitela", "widgets", "core", "render", "layout", "tests", "docs", "examples", "api")
    paths = tuple("/".join(rnd.choice(words) for _ in range(rnd.randint(1, 5))) + f"/{rnd.choice(words)}{i}.py"
                  for i in range(50_000))
    scanned = []

    def counted(query, texts, lowered, candidates):
        scanned.append(len(candidates))
        return rank(query, texts, lowered, candidates)

    monkeypatch.setattr(finder_module, "rank", counted)
    s = FinderState(paths)
    before = []
    for ch in "widpy":
        before.append(len(s.matches))
        s = s.handle(Key(ch))
    assert s.matches and scanned == before  # 50000, then only what the previous letter left
    assert s.matches == rank("widpy", s.texts, s.lowered, range(len(paths)))  # the same as a full search
    s.handle(Key("backspace"))
    assert len(scanned) == len(before)  # "widp" came from the cache


def test_demo_page_filters_previews_and_opens():
    t = Tester(App(PAGE.state, PAGE.update, PAGE.view), (100, 24))
    assert "/1920" in t.screen()
    t.type("wfind").press("enter")
    assert t.model.opened.startswith("tuitela/widgets/finder") and "Opened" in t.screen()
    assert "def finder" in t.screen() or "Notes about" in t.screen()  # the preview of the marked file
    t.press("esc")
    assert t.model.files.query.value == ""


def test_a_path_typed_whole_comes_before_the_ones_that_only_have_its_letters():
    paths = ("src/widgets/__init__.py", "src/widgets/data/__init__.py", "src/widget.py")
    assert rank("src/widget.py", paths, paths, range(len(paths)))[0] == 2
