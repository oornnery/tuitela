"""`find` is also the command palette (a note column), and one fuzzy matcher ranks the finder and autocomplete."""

from tuitela import App, Key, Text, Update, fx
from tuitela.testing import Tester
from tuitela.widgets.data.finder import FinderState, rank
from tuitela.widgets.input.autocomplete import AutocompleteState

COMMANDS = ("profile", "open file", "file: open recent", "toggle fullscreen")


def test_find_draws_the_note_on_the_right_and_answers_the_value():
    got = []

    def picked(m, value):
        got.append(value)
        return m

    update = Update()
    update.key("ctrl+p")(lambda m: (m, fx.find([("Save", "save", "ctrl+s"), ("Quit", "quit", "q")], on_pick=picked)))
    t = Tester(App(0, update, lambda m: Text("x")), (70, 24)).press("ctrl+p")
    line = next(row for row in t.screen().splitlines() if "Save" in row)
    assert line.rstrip(" │").endswith("ctrl+s") and line.index("Save") < line.index("ctrl+s")
    t.type("qu").press("enter")
    assert got == ["quit"] and t.dialog is None


def test_notes_are_not_searched_and_two_items_stay_text_and_value():
    state = FinderState((("Save", "save", "write the file"), ("Quit", "quit")))
    assert state.search("file").matches == () and state.note(0) == "write the file" and state.note(1) == ""
    assert state.search("qu").marked == "quit"


def test_autocomplete_ranks_with_the_finder_matcher():
    lowered = [c.lower() for c in COMMANDS]
    best = [COMMANDS[i] for i in rank("fle", COMMANDS, lowered, range(len(COMMANDS)))]
    typed = AutocompleteState(fuzzy=True)
    for ch in "fle":
        typed = typed.handle(Key(ch), COMMANDS)
    assert [m[0] for m in typed.matches(COMMANDS)] == best
    assert best[0] == "file: open recent"
