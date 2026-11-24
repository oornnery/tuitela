"""Modal editor: feed keys to an ModalEditorState and check text, cursor, mode and register; then the widget."""

import pytest

from tuitela import App, Click, Key, ModalEditor, MouseMove, Paste, Release, Scroll
from tuitela.render.node import render_to_string
from tuitela.testing import Tester
from tuitela.widgets.editor.modal import HERE, EditorCommand, ModalEditorState, feed, keys_of

TEXT = "hello world foo"
LINES = "one\ntwo\nthree"


def state(text: str, cursor: int = 0) -> ModalEditorState:
    s = ModalEditorState().load(text)
    s = s.set(buffer=s.buffer.set(cursor=cursor))
    return s.set(column=s.position[1])


def check(text, cursor, keys, want_text, want_cursor, mode="normal", register=None):
    s = feed(state(text, cursor), keys)
    assert (s.text, s.cursor, s.mode) == (want_text, want_cursor, mode)
    if register is not None:
        assert s.register == register
    return s


MOVES = [
    # text, cursor, keys, cursor after
    (TEXT, 0, "l", 1), (TEXT, 0, "3l", 3), (TEXT, 3, "h", 2), (TEXT, 0, "<right><right><left>", 1),
    (TEXT, 14, "l", 14), (TEXT, 0, "100l", 14), (TEXT, 0, "w", 6), (TEXT, 0, "2w", 12), (TEXT, 12, "b", 6),
    (TEXT, 0, "e", 4), (TEXT, 0, "2e", 10), (TEXT, 7, "0", 0), (TEXT, 7, "$", 14), (TEXT, 7, "<home>", 0),
    (TEXT, 0, "<end>", 14), ("   x y", 5, "^", 3), ("a.b c", 0, "w", 1), ("foo(bar)", 0, "w", 3),
    (LINES, 0, "j", 4), (LINES, 0, "2j", 8), (LINES, 8, "k", 4), (LINES, 0, "<down><down><up>", 4),
    (LINES, 0, "G", 8), (LINES, 9, "gg", 0), (LINES, 0, "2G", 4), (LINES, 0, ":3<enter>", 8),
    ("abcdef\nab\nabcdef", 5, "jj", 15), ("abcdef\nab\nabcdef", 5, "j", 8), ("ab\nabcdef", 0, "$j", 8),
    ("a\nb\n\nc\nd\n\ne", 0, "}", 4), ("a\nb\n\nc\nd\n\ne", 0, "2}", 9), ("a\nb\n\nc\nd\n\ne", 11, "{", 9),
    ("a\nb\n\nc", 0, "3}", 5), ("f(a[b]c)", 0, "%", 7), ("f(a[b]c)", 7, "%", 1), ("f(a[b]c)", 3, "%", 5),
    ("abc", 0, "%", 0), (TEXT, 0, "fo", 4), (TEXT, 0, "2fo", 7), (TEXT, 0, "to", 3), (TEXT, 14, "Fw", 6),
    (TEXT, 14, "Tw", 7), (TEXT, 0, "fo;", 7), (TEXT, 0, "fo;,", 4), (TEXT, 0, "to;", 6), (TEXT, 0, "fz", 0),
    ("one two one", 0, "/one<enter>", 8), ("one two one", 0, "/one<enter>n", 0), ("one two one", 0, "/one<enter>N", 0),
    ("one two one", 8, "?two<enter>", 4), ("a one\nb one", 2, "*", 8), ("x two one two", 2, "*n", 2),
    ("a" * 50 + "\n" + "b\n" * 30, 0, "<c-d>", 69), ("a\n" * 30, 40, "<c-u>", 20),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "after"), MOVES)
def test_motion(text, cursor, keys, after):
    s = feed(state(text, cursor), keys)
    assert (s.cursor, s.mode, s.text) == (after, "normal", text)


EDITS = [
    # text, cursor, keys, text after, cursor after, mode, register
    (TEXT, 0, "dw", "world foo", 0, "normal", "hello "),
    (TEXT, 0, "2dw", "foo", 0, "normal", "hello world "),
    (TEXT, 0, "d2w", "foo", 0, "normal", "hello world "),
    (TEXT, 6, "d$", "hello ", 5, "normal", "world foo"),
    (TEXT, 6, "D", "hello ", 5, "normal", "world foo"),
    (TEXT, 6, "d0", "world foo", 0, "normal", "hello "),
    (TEXT, 0, "de", " world foo", 0, "normal", "hello"),
    (TEXT, 0, "dfw", "orld foo", 0, "normal", "hello w"),
    (TEXT, 0, "dtw", "world foo", 0, "normal", "hello "),
    (TEXT, 0, "5x", " world foo", 0, "normal", "hello"),
    (TEXT, 14, "x", "hello world fo", 13, "normal", "o"),
    (TEXT, 1, "X", "ello world foo", 0, "normal", "h"),
    ("hello\nworld", 0, "wdw", "hello\n", 6, "normal", "world"),
    ("hello world\nfoo", 6, "dw", "hello \nfoo", 5, "normal", "world"),
    (LINES, 4, "dd", "one\nthree", 4, "normal", "two\n"),
    (LINES, 0, "2dd", "three", 0, "normal", "one\ntwo\n"),
    (LINES, 8, "dd", "one\ntwo", 4, "normal", "three\n"),
    (LINES, 0, "dj", "three", 0, "normal", "one\ntwo\n"),
    (LINES, 8, "dk", "one", 0, "normal", "two\nthree\n"),
    (LINES, 4, "dG", "one", 0, "normal", "two\nthree\n"),
    (LINES, 4, "dgg", "three", 0, "normal", "one\ntwo\n"),
    ("only", 2, "dd", "", 0, "normal", "only\n"),
    (LINES, 0, "yy", LINES, 0, "normal", "one\n"),
    (LINES, 0, "yj", LINES, 0, "normal", "one\ntwo\n"),
    (TEXT, 6, "yw", TEXT, 6, "normal", "world "),
    (TEXT, 6, "y$", TEXT, 6, "normal", "world foo"),
    (TEXT, 6, "yb", TEXT, 0, "normal", "hello "),
    (LINES, 0, "Y", LINES, 0, "normal", "one\n"),
    (TEXT, 0, "cwbye<esc>", "bye world foo", 2, "normal", "hello"),
    (TEXT, 4, "cwX<esc>", "hellX world foo", 4, "normal", "o"),
    (TEXT, 0, "c2wX<esc>", "X foo", 0, "normal", "hello world"),
    (TEXT, 6, "C!<esc>", "hello !", 6, "normal", "world foo"),
    (TEXT, 0, "s<esc>", "ello world foo", 0, "normal", "h"),
    (LINES, 4, "ccTWO<esc>", "one\nTWO\nthree", 6, "normal", "two\n"),
    (LINES, 4, "SX<esc>", "one\nX\nthree", 4, "normal", "two\n"),
    (TEXT, 0, "rx", "xello world foo", 0, "normal", None),
    (TEXT, 0, "3rx", "xxxlo world foo", 2, "normal", None),
    (TEXT, 13, "5rx", TEXT, 13, "normal", None),
    (TEXT, 0, "~", "Hello world foo", 1, "normal", None),
    (TEXT, 0, "3~", "HELlo world foo", 3, "normal", None),
    (LINES, 0, "J", "one two\nthree", 3, "normal", None),
    (LINES, 0, "3J", "one two three", 7, "normal", None),
    ("a\n    b", 0, "J", "a b", 1, "normal", None),
    ("f(\n)", 0, "J", "f()", 2, "normal", None),
    ("last", 0, "J", "last", 0, "normal", None),
    (LINES, 0, ">>", "    one\ntwo\nthree", 4, "normal", None),
    (LINES, 0, "2>>", "    one\n    two\nthree", 4, "normal", None),
    (LINES, 0, ">j", "    one\n    two\nthree", 4, "normal", None),
    ("      x", 0, "<<", "  x", 2, "normal", None),
    ("  x", 0, "<<", "x", 0, "normal", None),
    ("x\n", 0, ">>", "    x\n", 4, "normal", None),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at", "mode", "register"), EDITS)
def test_edit(text, cursor, keys, want, at, mode, register):
    check(text, cursor, keys, want, at, mode, register)


OBJECTS = [
    ("say hello world", 5, "diw", "say  world", 4, "hello"),
    ("say hello world", 5, "daw", "say world", 4, "hello "),
    ("say hello", 5, "daw", "say", 2, " hello"),
    ("a   b", 2, "diw", "ab", 1, "   "),
    ("a   b", 2, "daw", "a", 0, "   b"),
    ('x = "hi there" + 1', 6, 'di"', 'x = "" + 1', 5, "hi there"),
    ('x = "hi there" + 1', 6, 'da"', "x =  + 1", 4, '"hi there"'),
    ('x = "hi"', 0, 'di"', 'x = ""', 5, "hi"),
    ("x = 'a'", 5, "di'", "x = ''", 5, "a"),
    ("f(a, (b))", 3, "di(", "f()", 2, "a, (b)"),
    ("f(a, (b))", 3, "da(", "f", 0, "(a, (b))"),
    ("f(a, (b))", 6, "di)", "f(a, ())", 6, "b"),
    ("f(a, (b))", 6, "dib", "f(a, ())", 6, "b"),
    ("f(a, (b))", 1, "di(", "f()", 2, "a, (b)"),
    ("f(a, (b))", 8, "di(", "f()", 2, "a, (b)"),
    ("x[1, 2]", 3, "di[", "x[]", 2, "1, 2"),
    ("x[1, 2]", 3, "di]", "x[]", 2, "1, 2"),
    ("if {a}", 4, "di{", "if {}", 4, "a"),
    ("if {a}", 4, "diB", "if {}", 4, "a"),
    ("a{\n  b\n}", 4, "di{", "a{\n}", 3, "  b\n"),
    ("no brackets", 3, "di(", "no brackets", 3, ""),
    ('no "quote', 4, 'di"', 'no "quote', 4, ""),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at", "register"), OBJECTS)
def test_text_object(text, cursor, keys, want, at, register):
    check(text, cursor, keys, want, at, "normal", register)


def test_change_text_object_enters_insert():
    s = check("f(old)", 3, "ci(new", "f(new)", 5, "insert")
    assert feed(s, "<esc>").cursor == 4


PASTES = [
    (TEXT, 0, "ywP", "hello hello world foo", 5),
    (TEXT, 0, "ywp", "hhello ello world foo", 6),
    (TEXT, 0, "yw$p", "hello world foohello ", 20),
    (TEXT, 0, "x2p", "eh" + "hllo world foo", 2),
    (LINES, 0, "yyp", "one\none\ntwo\nthree", 4),
    (LINES, 4, "yyP", "one\ntwo\ntwo\nthree", 4),
    (LINES, 0, "yy2p", "one\none\none\ntwo\nthree", 4),
    (LINES, 8, "yyp", "one\ntwo\nthree\nthree", 14),
    ("  a\nb", 0, "yyjp", "  a\nb\n  a", 8),
    (LINES, 0, "ddp", "two\none\nthree", 4),
    ("ab", 0, "p", "ab", 0),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at"), PASTES)
def test_paste(text, cursor, keys, want, at):
    check(text, cursor, keys, want, at)


INSERTS = [
    (TEXT, 6, "iX<esc>", "hello Xworld foo", 6),
    (TEXT, 6, "aX<esc>", "hello wXorld foo", 7),
    ("  ab", 3, "IX<esc>", "  Xab", 2),
    (TEXT, 0, "A!<esc>", TEXT + "!", 15),
    (LINES, 0, "onew<esc>", "one\nnew\ntwo\nthree", 6),
    (LINES, 4, "Onew<esc>", "one\nnew\ntwo\nthree", 6),
    ("", 0, "ihi<enter>there<esc>", "hi\nthere", 7),
    ("x", 0, "i<esc>", "x", 0),
    ("ab", 0, "a<esc>", "ab", 0),
    ("ab", 0, "iX<c-[>", "Xab", 0),
    ("ab", 0, "i<tab><esc>", "    ab", 3),
    ("ab", 2, "a<bs><esc>", "a", 0),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at"), INSERTS)
def test_insert(text, cursor, keys, want, at):
    check(text, cursor, keys, want, at)


def test_insert_mode_keeps_typing_until_escape():
    s = feed(state("ab"), "ixy")
    assert (s.mode, s.text, s.cursor) == ("insert", "xyab", 2)


VISUAL = [
    (TEXT, 0, "vlld", "lo world foo", 0, "hel"),
    (TEXT, 0, "ved", " world foo", 0, "hello"),
    (TEXT, 0, "vex", " world foo", 0, "hello"),
    (TEXT, 6, "vey", TEXT, 6, "world"),
    (TEXT, 4, "vhhy", TEXT, 2, "llo"),
    (TEXT, 0, "vec!<esc>", "! world foo", 0, "hello"),
    (TEXT, 0, "ve~", "HELLO world foo", 0, None),
    (LINES, 0, "Vd", "two\nthree", 0, "one\n"),
    (LINES, 0, "Vjd", "three", 0, "one\ntwo\n"),
    (LINES, 4, "Vjy", LINES, 4, "two\nthree\n"),
    (LINES, 0, "Vj>", "    one\n    two\nthree", 4, None),
    (LINES, 4, "Vkd", "three", 0, "one\ntwo\n"),
    (TEXT, 2, "vlohd", "ho world foo", 1, "ell"),
    (TEXT, 0, "vlVd", "", 0, TEXT + "\n"),
    (TEXT, 0, "vl<esc>x", "hllo world foo", 1, "e"),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at", "register"), VISUAL)
def test_visual(text, cursor, keys, want, at, register):
    check(text, cursor, keys, want, at, "insert" if keys.endswith("!") else "normal", register)


def test_visual_span_and_mode():
    s = feed(state(LINES), "v")
    assert (s.mode, s.visual_span()) == ("visual", (0, 1))
    s = feed(s, "j")
    assert (s.mode, s.visual_span()) == ("visual", (0, 5))
    s = feed(s, "V")
    assert (s.mode, s.visual_span()) == ("visual-line", (0, 7))
    assert feed(s, "V").mode == "normal"
    assert feed(state(TEXT), "vv").mode == "normal"


UNDO = [
    (TEXT, 0, "dwu", TEXT, 0),
    (TEXT, 0, "dwu<c-r>", "world foo", 0),
    (TEXT, 0, "dwdwuu", TEXT, 0),
    (TEXT, 0, "dwdw2u", TEXT, 0),
    (TEXT, 0, "ihey you <esc>u", TEXT, 0),
    (TEXT, 0, "cwbye<esc>u", TEXT, 0),
    (LINES, 0, "3Ju", LINES, 2),
    (TEXT, 0, "u", TEXT, 0),
    (TEXT, 0, "<c-r>", TEXT, 0),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at"), UNDO)
def test_undo_redo(text, cursor, keys, want, at):
    check(text, cursor, keys, want, at)


def test_undo_at_oldest_change_says_so():
    assert feed(state(TEXT), "u").message == "already at oldest change"


REPEATS = [
    (TEXT, 0, "x.", "llo world foo", 0),
    (TEXT, 0, "x3.", "o world foo", 0),
    (TEXT, 0, "dw.", "foo", 0),
    (LINES, 0, "dd.", "three", 0),
    (TEXT, 0, "cwbye<esc>w.", "bye bye foo", 6),
    (TEXT, 0, "ihey <esc>w.", "hey hey hello world foo", 7),
    (LINES, 0, "Ax<esc>j.", "onex\ntwox\nthree", 8),
    (TEXT, 0, "~.", "HEllo world foo", 2),
    (LINES, 0, ">>j.", "    one\n    two\nthree", 12),
    (TEXT, 0, "rxl.", "xxllo world foo", 1),
    (TEXT, 0, "yw.", TEXT, 0),
    (TEXT, 0, ".", TEXT, 0),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at"), REPEATS)
def test_repeat(text, cursor, keys, want, at):
    check(text, cursor, keys, want, at)


def test_repeat_of_a_paste_inside_insert():
    s = state("ab").handle(Key("i")).handle(Paste("XY"))
    s = feed(s, "<esc>l.")
    assert s.text == "XYXYab"


def test_change_is_one_undo_step_after_repeat():
    s = feed(state(TEXT), "dw.u")
    assert s.text == "world foo"


SEARCH = [
    ("a foo b foo", 0, "/foo<enter>", 2, "foo", True),
    ("a foo b foo", 2, "/foo<enter>", 8, "foo", True),
    ("a foo b foo", 8, "/foo<enter>", 2, "foo", True),
    ("a foo b foo", 0, "/zzz<enter>", 0, "zzz", True),
    ("a foo b foo", 0, "/foo<enter>/<enter>", 8, "foo", True),
    ("a foo b foo", 0, "?foo<enter>", 8, "foo", True),
    ("a foo b foo", 0, "/foo<enter>:noh<enter>", 2, "foo", False),
    ("a foo b foo", 0, "/fo<bs><bs><bs><bs>", 0, "", False),
    ("a foo b foo", 0, "/foo<esc>", 0, "", False),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "at", "search", "highlight"), SEARCH)
def test_search(text, cursor, keys, at, search, highlight):
    s = feed(state(text, cursor), keys)
    assert (s.cursor, s.search, s.highlight, s.mode) == (at, search, highlight, "normal")


def test_search_not_found_and_star_without_word():
    assert feed(state("abc"), "/zz<enter>").message == "pattern not found: zz"
    assert feed(state("a  b", 1), "*").message == "no word under the cursor"
    assert feed(state("abc"), "n").cursor == 0


EX = [
    ("foo bar foo\nfoo", 0, ":s/foo/X/<enter>", "X bar foo\nfoo", "1 substitution"),
    ("foo bar foo\nfoo", 0, ":s/foo/X/g<enter>", "X bar X\nfoo", "2 substitutions"),
    ("foo bar foo\nfoo", 0, ":%s/foo/X/g<enter>", "X bar X\nX", "3 substitutions"),
    ("foo bar foo\nfoo", 0, ":%s/foo/X<enter>", "X bar foo\nX", "2 substitutions"),
    ("a/b", 0, ":s/\\//-/<enter>", "a-b", "1 substitution"),
    ("abc", 0, ":s/zz/X/<enter>", "abc", "pattern not found: zz"),
    ("abc", 0, ":s//X/<enter>", "abc", "empty pattern"),
    ("abc", 0, ":!!<enter>", "abc", "not an editor command: !!"),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "message"), EX)
def test_ex_commands(text, cursor, keys, want, message):
    s = feed(state(text, cursor), keys)
    assert (s.text, s.message, s.mode) == (want, message, "normal")


def test_substitute_undoes_at_once():
    assert feed(state("foo\nfoo"), ":%s/foo/x/<enter>u").text == "foo\nfoo"


@pytest.mark.parametrize(("line", "command"), [
    ("w", EditorCommand("w")), ("w notes.txt", EditorCommand("w", "notes.txt")), ("q", EditorCommand("q")),
    ("q!", EditorCommand("q", bang=True)), ("wq", EditorCommand("wq")), ("x", EditorCommand("wq")),
    ("e other.py", EditorCommand("e", "other.py")), ("bn", EditorCommand("bn")), ("help", EditorCommand("help")),
])
def test_app_commands_are_reported(line, command):
    s = feed(state("abc"), ":" + line)
    assert s.handle(Key("enter")).request == command
    assert s.handle(Key("x")).request is None
    done = s.handle(Key("enter"))
    assert (done.request, done.mode) == (command, "normal")
    assert done.handle(Key("l")).request is None


def test_goto_line_and_empty_command():
    assert feed(state(LINES), ":2<enter>").cursor == 4
    assert feed(state(LINES), ":99<enter>").cursor == 8
    assert feed(state(LINES, 4), ":<enter>").cursor == 4
    assert feed(state(LINES), ":abc<bs><bs><bs><bs>").mode == "normal"


COUNTS = [
    (TEXT, 0, "2d2w", "", 0),
    ("abcdefghijkl", 0, "12x", "", 0),
    ("abcdefghijkl", 0, "10x", "kl", 0),
    (LINES, 0, "3dd", "", 0),
    (LINES, 0, "9dd", "", 0),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at"), COUNTS)
def test_counts(text, cursor, keys, want, at):
    check(text, cursor, keys, want, at)


def test_pending_keys_and_escape():
    s = feed(state(TEXT), "2d")
    assert s.pending == ("2", "d")
    assert feed(s, "<esc>").pending == ()
    assert feed(s, "<esc>").text == TEXT
    assert feed(state(TEXT), "g").pending == ("g",)
    assert feed(state(TEXT), "di").pending == ("d", "i")


@pytest.mark.parametrize("keys", ["Q", "dQ", "gQ", "diQ", "d2", "<f5>", "z", "&", "<c-x>", "f<up>", "d<f1>"])
def test_unknown_keys_do_nothing(keys):
    s = feed(state(TEXT, 3), keys)
    assert (s.text, s.cursor) == (TEXT, 3)


EDGES = [
    ("", 0, "x"), ("", 0, "dd"), ("", 0, "dw"), ("", 0, "p"), ("", 0, "J"), ("", 0, "~"), ("", 0, "diw"),
    ("", 0, "G"), ("", 0, "}"), ("", 0, "%"), ("", 0, "v$d"), ("", 0, "Vd"), ("", 0, "*"), ("", 0, "n"),
    ("", 0, ">>"), ("", 0, "<<"), ("", 0, "u"), ("", 0, "."), ("", 0, "cwx<esc>"), ("", 0, "o<esc>"),
    ("a", 0, "dl"), ("a", 0, "dh"), ("a", 0, "db"), ("a", 0, "de"), ("a", 0, "dj"), ("a", 0, "dk"),
    ("a\n", 2, "dd"), ("a\n\n", 2, "x"), ("\n\n", 1, "diw"), ("x", 0, "20p"), ("a b", 2, "dw"), ("ab", 1, "d$"),
]


@pytest.mark.parametrize(("text", "cursor", "keys"), EDGES)
def test_edges_do_not_crash(text, cursor, keys):
    s = feed(state(text, cursor), keys)
    assert 0 <= s.cursor <= len(s.text)


def test_dirty_flag_and_load():
    s = feed(state(TEXT), "l")
    assert not s.dirty
    s = feed(s, "x")
    assert s.dirty
    fresh = s.load("new")
    assert (fresh.text, fresh.dirty, fresh.cursor, fresh.buffer.undo_stack) == ("new", False, 0, ())


def test_mapping_runs_and_wins_over_built_ins():
    s = state(TEXT).map(" d", lambda st: st.set(message="mapped"))
    assert feed(s, " ").pending == (" ",)
    assert feed(s, " d").message == "mapped"
    assert feed(s.map("x", lambda st: st.set(message="no x")), "x").text == TEXT
    assert feed(s, "x").text == TEXT[1:]
    opener = state(TEXT).map("<c-p>", lambda st: feed(st, ":files<enter>"))
    assert opener.handle(Key("ctrl+p")).request == EditorCommand("files")


def test_keys_of_tokens():
    assert keys_of("ab<esc><CR><c-r><lt><space><up>\n") == (
        "a", "b", "esc", "enter", "ctrl+r", "<", " ", "up", "enter")


# ---------------------------------------------------------------- messages other than keys


def test_paste_inserts_in_every_mode():
    assert state("ab", 1).handle(Paste("XY")).text == "aXYb"
    s = feed(state("ab"), "i").handle(Paste("XY"))
    assert (s.text, s.mode) == ("XYab", "insert")
    s = feed(state("abc"), "vl").handle(Paste("Z"))
    assert (s.text, s.mode) == ("Zc", "normal")
    s = feed(state("abc"), ":").handle(Paste("noh"))
    assert (s.prompt.value, s.text) == ("noh", "abc")


def test_click_moves_the_cursor():
    s = state("hello\nworld")
    assert s.handle(Click(5, 1, target=(HERE, 1, 2))).cursor == 9
    assert s.handle(Click(99, 0, target=(HERE, 0, 2))).cursor == 4
    assert s.handle(Click(0, 0, target=(HERE, 0, 2))).cursor == 0
    assert s.handle(Click(5, 1, target=("other", 1, 2))).cursor == 0
    assert feed(s, ":").handle(Click(3, 0, target=(HERE, 0, 0))).mode == "normal"
    insert = feed(s, "i").handle(Click(5, 0, target=(HERE, 0, 0)))
    assert (insert.mode, insert.cursor) == ("insert", 5)


def test_wheel_moves_down_and_other_mouse_messages_are_ignored():
    s = state("a\n" * 20)
    assert s.handle(Scroll(0, 0, 1, target=(HERE, 0, 0))).position[0] == 3
    for msg in (MouseMove(1, 1), Release(1, 1), Scroll(0, 0, 1), Click(1, 1), object()):
        assert s.handle(msg) == s
        assert not s.handles(msg)


def test_handles_depends_on_the_mode():
    s = state(TEXT)
    assert s.handles(Key("j")) and s.handles(Key("3")) and s.handles(Key("d"))
    assert not s.handles(Key("ctrl+q")) and not s.handles(Key("f5"))
    assert feed(s, "d").handles(Key("ctrl+q"))
    insert = feed(s, "i")
    assert insert.handles(Key("q")) and insert.handles(Key("esc")) and not insert.handles(Key("ctrl+q"))
    assert feed(s, ":").handles(Key("ctrl+q"))
    assert s.handles(Paste("x"))
    assert s.handles(Click(0, 0, target=(HERE, 0, 0)))


def test_scroll_top_follows_the_cursor():
    s = state("x\n" * 100).set(rows=10)
    assert feed(s, "50j").top == 41
    assert feed(s, "50j20k").top == 30
    assert feed(s, "G").top == 91


# ---------------------------------------------------------------- the widget


def screen(s: ModalEditorState, w: int = 40, h: int = 5, **kw) -> list[str]:
    return render_to_string(ModalEditor(s, **kw), w, h).split("\n")


def test_status_line_shows_mode_position_and_pending_keys():
    s = state("def f():\n    return 1")
    assert "NORMAL" in screen(s)[-1] and "1:1" in screen(s)[-1]
    lines = screen(feed(s, "j2d"))
    assert "2d" in lines[-1] and "2:1" in lines[-1]
    assert "INSERT" in screen(feed(s, "i"))[-1]
    assert "VISUAL " in screen(feed(s, "v"))[-1]
    assert "VISUAL-LINE" in screen(feed(s, "V"))[-1]
    assert ":wq" in screen(feed(s, ":wq"))[-1] and "COMMAND" in screen(feed(s, ":"))[-1]
    assert "/ret" in screen(feed(s, "/ret"))[-1]
    assert "[+]" in screen(feed(s, "x"))[-1]
    assert "1 substitution" in screen(feed(s, ":s/f/g/<enter>"))[-1]


def test_line_numbers_absolute_relative_and_off():
    s = feed(state("a\nb\nc\nd"), "jj")
    assert [line[:2] for line in screen(s)[:4]] == ["1 ", "2 ", "3 ", "4 "]
    assert [line[:2] for line in screen(s, relative=True)[:4]] == ["2 ", "1 ", "3 ", "1 "]
    assert screen(s, line_numbers=False)[0].startswith("a")
    assert len(screen(s, status=False, h=4)) == 4 and "NORMAL" not in "".join(screen(s, status=False, h=4))


def test_view_scrolls_to_the_cursor():
    s = feed(state("\n".join(f"line {i}" for i in range(50))), "40j")
    lines = screen(s, h=6)
    assert "line 40" in lines[4] and "line 36" in lines[0]


def test_search_matches_are_highlighted_until_noh():
    from tuitela.render.node import render
    s = feed(state("foo bar foo"), "/bar<enter>0")
    buf = render(ModalEditor(s, line_numbers=False), 20, 2)
    assert buf.styles[4] != buf.styles[3]
    plain = render(ModalEditor(feed(s, ":noh<enter>"), line_numbers=False), 20, 2)
    assert plain.styles[4] == plain.styles[3]


# ---------------------------------------------------------------- the example editor


def load_example(root, monkeypatch):
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).parents[3] / "examples" / "editor.py"
    spec = importlib.util.spec_from_file_location("example_modal_editor", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", root)
    return module


@pytest.fixture
def editor(tmp_path, monkeypatch):
    (tmp_path / "main.py").write_text("print('hi')\n")
    (tmp_path / "notes.txt").write_text("notes\n")
    (tmp_path / "blob.bin").write_bytes(b"\0\1\2")
    e = load_example(tmp_path, monkeypatch)
    t = Tester(App(e.Editor(), e.update, e.view), (80, 20), cmds=True)
    return e, t, tmp_path


def ex(t: Tester, line: str) -> Tester:
    return t.type(":" + line).press("enter")


def test_example_opens_edits_and_writes_atomically(editor):
    _e, t, root = editor
    ex(t, "e main.py")
    assert t.model.current.path == root / "main.py" and "print" in t.screen() and "main.py" in t.screen()
    t.press("x")
    assert "[modified]" in t.screen() and "main.py +" in t.screen()
    ex(t, "w")
    assert (root / "main.py").read_text() == "rint('hi')\n"
    assert not t.model.current.editor.dirty and "[modified]" not in t.screen()
    assert not [p for p in root.iterdir() if p.name.endswith(".tmp")]


def test_example_quit_refuses_unsaved_changes(editor):
    _e, t, _root = editor
    ex(t, "e notes.txt")
    t.press("x")
    ex(t, "q")
    assert t.running and "unsaved: notes.txt" in t.screen()
    ex(t, "q!")
    assert not t.running


def test_example_write_quit(editor):
    _e, t, root = editor
    ex(t, "e notes.txt")
    t.press("x")
    ex(t, "wq")
    assert not t.running and (root / "notes.txt").read_text() == "otes\n"


def test_example_asks_before_overwriting_another_file(editor):
    _e, t, root = editor
    ex(t, "e main.py")
    ex(t, "w notes.txt")
    assert t.dialog is not None and str(root / "notes.txt") in t.dialog.question
    t.press("n")
    assert (root / "notes.txt").read_text() == "notes\n"
    ex(t, "w notes.txt")
    t.press("y")
    assert (root / "notes.txt").read_text() == "print('hi')\n"
    assert t.model.current.path == root / "main.py"
    ex(t, "w fresh.py")
    assert (root / "fresh.py").read_text() == "print('hi')\n" and t.dialog is None


def test_example_unnamed_buffer_needs_a_name_and_bad_files_are_refused(editor):
    _e, t, root = editor
    t.press("i").type("new text").press("esc")
    ex(t, "w")
    assert any("no file name" in m for m in t.toasts)
    ex(t, "w new.txt")
    assert (root / "new.txt").read_text() == "new text" and t.model.current.path == root / "new.txt"
    ex(t, "e blob.bin")
    assert any("binary" in m for m in t.toasts) and len(t.model.buffers) == 1
    ex(t, "zzz")
    assert any("unknown command :zzz" in m for m in t.toasts)


def test_example_buffers_finder_and_help(editor):
    e, t, _root = editor
    ex(t, "e main.py")
    ex(t, "e notes.txt")
    assert len(t.model.buffers) == 2 and t.model.active == 1
    t.press("g", "t")
    assert t.model.active == 0
    ex(t, "bp")
    assert t.model.active == 1
    ex(t, "e main.py")
    assert t.model.active == 0 and len(t.model.buffers) == 2
    t.press("ctrl+p")
    assert any("indexing" in m for m in t.toasts)
    t.app.model = t.model.set(files=e.scan())
    t.press(" ", "f")
    assert t.dialog is not None
    t.type("notes").press("enter")
    assert t.model.active == 1
    ex(t, "help")
    assert "Keys (Vim-like)" in t.screen()


@pytest.mark.parametrize("seed", range(8))
def test_random_keys_never_crash(seed):
    import random

    rng = random.Random(seed)
    keys = [*"hjklwbe0^$GgdcyvVxXrRpPuJ~.<>iaoOIA:/?nN*%fFtT;,{}()[]\"' 12", "esc", "enter", "backspace", "ctrl+r",
            "ctrl+d", "ctrl+u", "up", "down", "left", "right", "tab", "ctrl+["]
    s = state("def f(a, b):\n    return [a, (b)]\n\n# 'quote' \"x\"\n", 3)
    for _ in range(400):
        s = s.handle(Key(rng.choice(keys)) if rng.random() < 0.95 else Paste("p\nq"))
        assert 0 <= s.cursor <= len(s.text)
        render_to_string(ModalEditor(s, relative=True, language="python"), 30, 6)


# ---------------------------------------------------------------- registers


REGISTERS = [
    # text, cursor, keys, text after, cursor after, unnamed register after
    (LINES, 0, '"ayyj"Ayy"ap', "one\ntwo\none\ntwo\nthree", 8, "one\ntwo\n"),
    (LINES, 0, '"ayyjdd"ap', "one\nthree\none", 10, "two\n"),
    (LINES, 0, 'yyjdd"0p', "one\nthree\none", 10, "two\n"),
    (LINES, 0, 'dd"1p', "two\none\nthree", 4, "one\n"),
    (LINES, 0, 'ddjdd"2p', "two\none", 4, "three\n"),
    (LINES, 0, 'dddd"2P', "one\nthree", 0, "two\n"),
    (TEXT, 0, 'dw"-P', TEXT, 5, "hello "),
    (TEXT, 0, 'ddu"-p', TEXT, 0, TEXT + "\n"),
    (LINES, 0, '"_ddp', "two\nthree", 0, ""),
    (LINES, 0, 'yy"_ddp', "two\none\nthree", 4, "one\n"),
    (TEXT, 0, '"ayw"Aywl"ap', "hehello hello llo world foo", 13, "hello hello "),
    (TEXT, 0, '"Ayw"ap', "hhello ello world foo", 6, "hello "),
    (TEXT, 0, '"ayy"Ayw"aP', "hello world foo\nhello \nhello world foo", 0, "hello world foo\nhello \n"),
    (TEXT, 0, '"ap', TEXT, 0, ""),
    (TEXT, 0, '"zP', TEXT, 0, ""),
    (TEXT, 0, '"ax"bx"ap"bp', "lhelo world foo", 2, "e"),
    (TEXT, 0, '2"ax"ap', "lhelo world foo", 2, "he"),
    (TEXT, 0, '"a2x"a2p', "lhehelo world foo", 4, "he"),
    (TEXT, 0, 've"by"bP', "hellohello world foo", 4, "hello"),
    (TEXT, 0, '"ccwbye<esc>"cp', "byehello world foo", 7, "hello"),
    (TEXT, 0, '"!x', "ello world foo", 0, "h"),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at", "unnamed"), REGISTERS)
def test_registers(text, cursor, keys, want, at, unnamed):
    check(text, cursor, keys, want, at, register=unnamed)


def test_numbered_registers_shift_and_drop_the_ninth():
    s = feed(state("\n".join(str(i) for i in range(12))), "dd" * 11)
    names = {name: text for name, text, _ in s.registers}
    assert [names[str(i)] for i in range(1, 10)] == [f"{i}\n" for i in range(10, 1, -1)]
    assert "0" not in names and "-" not in names


def test_small_deletes_and_yanks_keep_the_numbered_registers():
    s = feed(state(LINES), "ddxyl")
    names = {name: (text, kind) for name, text, kind in s.registers}
    assert names == {"1": ("one\n", "line"), "-": ("t", "char"), "0": ("w", "char")}


def test_register_listing():
    assert feed(state(TEXT), ":reg<enter>").message == "no registers"
    s = feed(state(LINES), '"ayyj"byy:reg<enter>')
    assert s.message.split("\n") == ["Type Name Content", '  l  ""   two^J', '  l  "a   one^J', '  l  "b   two^J']
    assert feed(s, ":registers b<enter>").message.split("\n")[1:] == ['  l  "b   two^J']
    assert "^J" in screen(s, w=80)[-1]


# ---------------------------------------------------------------- marks


MARK_JUMPS = [
    # text, cursor, keys, cursor after
    (LINES, 6, "maG'a", 4), (LINES, 6, "maG`a", 6), ("  x\ny", 3, "maj'a", 2),
    (LINES, 6, "majjdd'a", 4), (LINES, 8, "makdd`a", 4), (LINES, 4, "maggdd'a", 0),
    (LINES, 4, "madd'a", 4), (LINES, 4, "maggOnew<esc>'a", 8), (LINES, 4, "maggyyp'a", 8),
    (LINES, 4, "mak3J'a", 0), (LINES, 6, "maj$x`a", 6),
    (LINES, 0, "'a", 0), (LINES, 0, "`z", 0), (LINES, 0, "m!'!", 0),
    (LINES, 0, "G''", 0), (LINES, 0, "G``", 0), (LINES, 2, "G``", 2), (LINES, 0, "G''''", 8),
    ("one two one", 4, "/one<enter>``", 4), ("a(b)", 1, "%``", 1), ("a two", 2, "*``", 2),
    (LINES, 4, ":3<enter>''", 4), (LINES, 0, "jj''", 8), ("x\n" * 30, 4, "L''", 4),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "after"), MARK_JUMPS)
def test_marks_and_jumps(text, cursor, keys, after):
    assert feed(state(text, cursor), keys).cursor == after


MARK_EDITS = [
    (LINES, 0, "jmaggd'a", "three", "one\ntwo\n"),
    (TEXT, 0, "wmab0d`a", "world foo", "hello "),
    (TEXT, 0, "wma0y`a", TEXT, "hello "),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "register"), MARK_EDITS)
def test_marks_as_operator_targets(text, cursor, keys, want, register):
    s = feed(state(text, cursor), keys)
    assert (s.text, s.register) == (want, register)


def test_marks_follow_edits_and_listing():
    s = feed(state("a\nb\nc\nd"), "jjmcjmdggmaO<esc>")
    assert [(name, line) for name, line, _ in s.marks if name != "'"] == [("a", 1), ("c", 3), ("d", 4)]
    s = feed(s, "jjjdd")
    assert [(name, line) for name, line, _ in s.marks if name != "'"] == [("a", 1), ("d", 3)]
    assert feed(state(TEXT), ":marks<enter>").message == "no marks"
    assert " a      2    0  a" in feed(s, ":marks<enter>").message.split("\n")
    assert s.load("x").marks == ()


# ---------------------------------------------------------------- macros


MACROS = [
    # text, cursor, keys, text after, cursor after
    (LINES, 0, "qaA!<esc>jq@a", "one!\ntwo!\nthree", 13),
    (LINES, 0, "qaA!<esc>jq2@a", "one!\ntwo!\nthree!", 15),
    (LINES, 0, "qaA!<esc>jq@a@@", "one!\ntwo!\nthree!", 15),
    (LINES, 0, "qaA!<esc>jq9@a", "one!\ntwo!\nthree!", 15),  # j fails on the last line: the replay stops
    (LINES, 0, "qaA!<esc>jq2@au", "one!\ntwo!\nthree", 14),
    (LINES, 0, "qaxq2@a.", "\ntwo\nthree", 0),
    (LINES, 0, "qaxqqAjq@a", "ne\nwo\nthree", 6),
    (LINES, 0, 'qaddq"ap', "tddwo\nthree", 2),
    (LINES, 0, "qai<lt><esc>q@a", "<<one\ntwo\nthree", 0),
    (LINES, 0, "qa:s/o/0/<enter>jq@a", "0ne\ntw0\nthree", 8),
    (LINES, 0, "qafzxq@a", "ne\ntwo\nthree", 0),  # f finds no z: the replay skips the x
    ("x\n" * 3, 0, "qaxjq5@a", "\n\n\n", 3),
    (LINES, 0, "qaqx@a", "ne\ntwo\nthree", 0),
    (LINES, 0, "@a", LINES, 0),
    (LINES, 0, "@@", LINES, 0),
    (LINES, 0, "@_", LINES, 0),
    (LINES, 0, "q!x", "ne\ntwo\nthree", 0),
    (LINES, 0, "qavq<esc>", LINES, 0),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at"), MACROS)
def test_macros(text, cursor, keys, want, at):
    check(text, cursor, keys, want, at)


def test_macro_recording_state_and_status_line():
    s = feed(state(LINES), "qa")
    assert s.macro_into == "a" and "recording @a" in screen(s)[-1]
    s = feed(s, "dw2j")
    assert s.macro_keys == ("d", "w", "2", "j")
    done = feed(s, "q")
    assert done.macro_into == "" and ("a", "dw2j", "char") in done.registers
    assert "recording" not in screen(done)[-1]
    assert feed(s, "iq").macro_into == "a"  # q types in insert mode
    assert feed(s, "fq").macro_into == "a"  # and is a character after f


def test_macro_records_pastes_and_keys_of_nested_commands_once():
    s = feed(state("ab"), "qai").handle(Paste("x\ny"))
    s = feed(s, "<esc>.q")
    assert ("a", "ix<enter>y<esc>.", "char") in s.registers


def test_macro_that_calls_itself_stops_with_a_message():
    out = feed(state(LINES), "qa@aq@a")
    assert out.message == "macro stopped: it calls itself too deep" and out.macro_depth == 0
    loop = state("x\n" * 5).set(registers=(("a", "xj@a", "char"),))
    out = feed(loop, "@a")  # the classic recursive macro: it ends when j fails on the last line
    assert (out.text, out.message, out.macro_depth) == ("\n" * 5, "", 0)
    long = feed(loop.load("x\n" * 80), "@a")
    assert long.text.count("x") == 80 - 50 and "too deep" in long.message
    assert feed(state(LINES), "@a").message == "register a is empty"
    assert feed(state(LINES), "@@").message == "no previous macro"


# ---------------------------------------------------------------- block visual


SHORT = "abcd\na\nabcd"
BLOCKS = [
    # text, cursor, keys, text after, cursor after, unnamed register after
    ("abc\nabc\nabc", 0, "<c-v>jld", "c\nc\nabc", 0, "ab\nab"),
    ("abc\nabc\nabc", 0, "<c-v>jlx", "c\nc\nabc", 0, "ab\nab"),
    ("abc\nabc\nabc", 4, "<c-v>kly", "abc\nabc\nabc", 0, "ab\nab"),
    ("abc\nabc\nabc", 0, "<c-v>jj$d", "\n\n", 0, "abc\nabc\nabc"),
    (SHORT, 2, "<c-v>jjd", "abd\na\nabd", 2, "c\n\nc"),
    (SHORT, 1, "<c-v>jjlx", "ad\na\nad", 1, "bc\n\nbc"),
    ("abc\nabc", 0, "<c-v>jIX<esc>", "Xabc\nXabc", 0, ""),
    ("abc\n\nabc", 0, "<c-v>jjI# <esc>", "# abc\n\n# abc", 0, ""),
    (SHORT, 2, "<c-v>jjIX<esc>", "abXcd\na\nabXcd", 2, ""),
    (SHORT, 1, "<c-v>jjlAX<esc>", "abcXd\na  X\nabcXd", 3, ""),
    (SHORT, 1, "<c-v>jj$AX<esc>", "abcdX\naX\nabcdX", 4, ""),
    ("a\nabc", 3, "<c-v>lkAX<esc>", "a  X\nabcX", 3, ""),
    ("abc\nabc", 0, "<c-v>jlcZ<esc>", "Zc\nZc", 0, "ab\nab"),
    (SHORT, 2, "<c-v>jjcZ<esc>", "abZd\na\nabZd", 2, "c\n\nc"),
    ("abc\nabc", 0, "<c-v>jIX<enter>Y<esc>", "X\nYabc\nabc", 2, ""),
    ("abc\nabc", 1, "<c-v>jIX<bs><esc>", "abc\nabc", 0, ""),
    ("abc\nabc", 0, "<c-v>j~", "Abc\nAbc", 0, ""),
    ("abc\nabc", 0, "<c-v>j>", "    abc\n    abc", 4, ""),
    ("abc\nabc", 0, "<c-v>jly$p", "abcab\nabcab", 3, "ab\nab"),
    ("abc\nabc", 0, "<c-v>jlyP", "ababc\nababc", 0, "ab\nab"),
    ("abc\nabc", 0, "<c-v>jly2P", "abababc\nabababc", 0, "ab\nab"),
    ("abc\nx\nabc", 0, "<c-v>jjyjp", "abc\nxa\naxbc\n a", 5, "a\nx\na"),
    ("ab\nabcd", 0, "<c-v>j$yjp", "ab\naab  bcd\n abcd", 4, "ab\nabcd"),
    ("abc\nabc", 0, '<c-v>jl"ay"aP', "ababc\nababc", 0, "ab\nab"),
    ("abc\nabc", 0, "<c-v>jlo<esc>", "abc\nabc", 0, ""),
    ("abc\nabc", 0, "<c-v>jlvd", "c", 0, "abc\nab"),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at", "unnamed"), BLOCKS)
def test_block_visual(text, cursor, keys, want, at, unnamed):
    s = check(text, cursor, keys, want, at, register=unnamed)
    assert s.block() is None


def test_block_selection_bounds_mode_and_drawing():
    from tuitela.render.node import render

    s = feed(state("abcd\nab\nabcd", 1), "<c-v>jjl")
    assert (s.mode, s.block(), s.visual_span()) == ("visual-block", (0, 2, 1, 3), None)
    assert feed(s, "$").block() == (0, 2, 1, None)
    assert feed(s, "<c-v>").mode == "normal" and feed(s, "v").mode == "visual" and feed(s, "V").anchor == 1
    assert "VISUAL-BLOCK" in screen(s)[-1]
    buf = render(ModalEditor(s, line_numbers=False), 10, 4)
    w = buf.w
    plain, picked = buf.styles[0], buf.styles[1]
    assert plain != picked and buf.styles[2] == picked and buf.styles[w + 1] == picked
    assert buf.styles[w + 2] == plain and buf.styles[3] == plain  # a short line and the column after the block
    assert feed(state("ab\ncd"), "<c-v>j").handle(Paste("X")).mode == "normal"


def test_block_visual_on_empty_and_one_line_texts():
    assert feed(state(""), "<c-v>d").text == ""
    assert feed(state(""), "<c-v>IX<esc>").text == "X"
    assert feed(state("abc"), "<c-v>lAX<esc>").text == "abXc"


# ---------------------------------------------------------------- small motions and edits


SMALL = [
    # text, cursor, keys, text after, cursor after
    ("a.b c.d e", 0, "W", "a.b c.d e", 4), ("a.b c.d e", 0, "2W", "a.b c.d e", 8),
    ("a.b c.d e", 8, "B", "a.b c.d e", 4), ("a.b c.d e", 0, "E", "a.b c.d e", 2),
    ("a.b c.d e", 0, "2E", "a.b c.d e", 6), ("a.b c.d", 0, "dW", "c.d", 0), ("a.b c.d", 0, "cWx<esc>", "x c.d", 0),
    ("a.b c.d", 4, "dB", "c.d", 0), ("a.b c.d", 0, "dE", " c.d", 0),
    ("hello world", 8, "ge", "hello world", 4), ("hello world", 8, "2ge", "hello world", 0),
    ("a.b c", 2, "ge", "a.b c", 1), ("a.b c", 4, "gE", "a.b c", 2), ("a\n\nb", 3, "ge", "a\n\nb", 2),
    ("a\n\nb", 3, "gege", "a\n\nb", 0), ("ab", 0, "ge", "ab", 0), ("hello world", 8, "dge", "hellld", 4),
    ("a\n    b\nc", 0, "gJ", "a    b\nc", 1), ("a\nb\nc", 0, "3gJ", "abc", 2), ("last", 0, "gJ", "last", 0),
    ("a\nb", 0, "gJu", "a\nb", 0),
    ("hello world", 0, "g~w", "HELLO world", 0), ("hello world", 0, "g~~", "HELLO WORLD", 0),
    ("hello world", 0, "g~g~", "HELLO WORLD", 0), ("hello world", 6, "g~iw", "hello WORLD", 6),
    ("ab\ncd\nef", 0, "2g~~", "AB\nCD\nef", 0), ("hello world", 0, "g~w.", "hello world", 0),
    ("hello world", 0, "g~$", "HELLO WORLD", 0),
]


@pytest.mark.parametrize(("text", "cursor", "keys", "want", "at"), SMALL)
def test_word_motions_join_and_case(text, cursor, keys, want, at):
    check(text, cursor, keys, want, at)


SCREEN = "\n".join(f"line {i}" for i in range(40))


@pytest.mark.parametrize(("keys", "line"), [("H", 10), ("3H", 12), ("L", 19), ("2L", 18), ("M", 14), ("99H", 19)])
def test_screen_lines(keys, line):
    s = state(SCREEN, SCREEN.index("line 12")).set(rows=10, top=10)
    assert feed(s, keys).position[0] == line


def test_screen_line_as_operator_target_and_on_a_short_text():
    s = state(SCREEN, SCREEN.index("line 12")).set(rows=10, top=10)
    assert feed(s, "dL").text.count("\n") == 39 - 8  # lines 12 to 19 went away
    assert feed(state(LINES), "L").position == (2, 0)
    assert feed(state(LINES, 8), "H").position == (0, 0)
    assert feed(state(LINES), "M").position == (1, 0)


@pytest.mark.parametrize("seed", range(8))
def test_random_keys_with_registers_marks_macros_and_blocks_never_crash(seed):
    import random

    rng = random.Random(seed)
    keys = [*"hjklwbeWBEHML$GgdcyxpPuJ~.iaIA\"'`m@qab01_-<>", "esc", "ctrl+v", "ctrl+r", "enter", "backspace"]
    s = state("def f(a, b):\n    return [a, (b)]\n\nxy\n" * 3, 3)
    for _ in range(400):
        s = s.handle(Key(rng.choice(keys)))
        assert 0 <= s.cursor <= len(s.text) and s.macro_depth == 0
        assert all(line <= s.text.count("\n") for _, line, _ in s.marks)
        render_to_string(ModalEditor(s), 30, 6)
