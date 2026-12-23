"""The example editor (`examples/editor/`): files, buffers, search, tree, history and safe quitting."""

import pytest
from editor import commands
from editor.keys import update
from editor.view import view

from tuitela import App, AppKeys, Click
from tuitela.testing import Tester


@pytest.fixture
def editor(tmp_path):
    (tmp_path / "main.py").write_text("print('hi')\n")
    (tmp_path / "notes.txt").write_text("notes\nmore notes\n")
    (tmp_path / "blob.bin").write_bytes(b"\0\1\2")
    model, init = commands.start(tmp_path)
    t = Tester(App(model, update, view, init=init, keys=AppKeys(quit=()),
                      confirm_quit=commands.quit_question), (100, 30), cmds=True)
    return t, tmp_path


def ex(t: Tester, line: str) -> Tester:
    return t.type(":" + line).press("enter")


def test_opens_edits_and_writes_atomically(editor):
    t, root = editor
    assert t.model.files == ("blob.bin", "main.py", "notes.txt") and t.focus == ("buffers", 0, "editor")
    ex(t, "e main.py")
    assert t.model.current.path == root / "main.py" and "print" in t.screen() and "python" in t.screen()
    t.press("x")
    assert "[modified]" in t.screen() and "main.py +" in t.screen() and "1 unsaved" in t.screen()
    ex(t, "w")
    assert (root / "main.py").read_text() == "rint('hi')\n"
    assert not t.model.current.editor.dirty and "[modified]" not in t.screen()
    assert not [p for p in root.iterdir() if p.name.endswith(".tmp")]


def test_quit_with_unsaved_changes_asks_and_can_save_all(editor):
    t, root = editor
    ex(t, "e notes.txt")
    t.press("x")
    ex(t, "e main.py")
    t.press("x")
    ex(t, "q")
    assert t.running and "Unsaved changes in notes.txt, main.py" in t.screen()
    t.press("esc")
    assert t.running
    t.press("ctrl+c")
    t.click(("option", 0))  # save all and quit
    assert not t.running
    assert (root / "notes.txt").read_text() == "otes\nmore notes\n" and (root / "main.py").read_text() == "rint('hi')\n"


def test_quit_without_saving_and_force_quit(editor):
    t, root = editor
    ex(t, "e notes.txt")
    t.press("x")
    t.press("ctrl+q")
    t.press("2")  # quit without saving
    assert not t.running and (root / "notes.txt").read_text() == "notes\nmore notes\n"


def test_clean_quit_and_q_bang(editor):
    t, _root = editor
    ex(t, "e notes.txt")
    t.press("x")
    ex(t, "q!")
    assert not t.running


def test_write_quit(editor):
    t, root = editor
    ex(t, "e notes.txt")
    t.press("x")
    ex(t, "wq")
    assert not t.running and (root / "notes.txt").read_text() == "otes\nmore notes\n"


def test_asks_before_overwriting_another_file(editor):
    t, root = editor
    ex(t, "e main.py")
    ex(t, "w notes.txt")
    assert t.dialog is not None and str(root / "notes.txt") in t.dialog.question
    t.press("n")
    assert (root / "notes.txt").read_text() == "notes\nmore notes\n"
    ex(t, "w notes.txt")
    t.press("y")
    assert (root / "notes.txt").read_text() == "print('hi')\n"
    assert t.model.current.path == root / "main.py"
    ex(t, "w fresh.py")
    assert (root / "fresh.py").read_text() == "print('hi')\n" and t.dialog is None


def test_unnamed_buffer_needs_a_name_and_bad_files_are_refused(editor):
    t, root = editor
    t.press("i").type("new text").press("esc")
    ex(t, "w")
    assert any("no file name" in m for m in t.toasts)
    t.press("ctrl+s")
    assert any("unnamed buffers" in m for m in t.toasts)
    ex(t, "w new.txt")
    assert (root / "new.txt").read_text() == "new text" and t.model.current.path == root / "new.txt"
    ex(t, "e blob.bin")
    assert any("binary" in m for m in t.toasts) and len(t.model.buffers) == 1
    ex(t, "zzz")
    assert any("unknown command :zzz" in m for m in t.toasts)


def test_buffers_tabs_finder_and_help(editor):
    t, _root = editor
    ex(t, "e main.py")
    ex(t, "e notes.txt")
    assert len(t.model.buffers) == 2 and t.model.active == 1
    t.press("g", "t")
    assert t.model.active == 0
    ex(t, "bp")
    assert t.model.active == 1
    t.send(Click(3, 1))  # the first tab
    assert t.model.active == 0 and t.focus == ("buffers", 0, "editor")
    t.send(Click(3, 1))  # the active one: the keys stay with the editor
    assert t.focus == ("buffers", 0, "editor")
    ex(t, "e main.py")
    assert t.model.active == 0 and len(t.model.buffers) == 2
    t.press(" ", "f")
    assert t.dialog is not None and "notes" in t.screen()
    t.type("notes").press("enter")
    assert t.model.active == 1 and t.focus == ("buffers", 1, "editor")
    ex(t, "help")
    assert "Keys (Vim-like)" in t.screen()


def test_close_buffer_asks_when_modified(editor):
    t, _root = editor
    ex(t, "e main.py")
    ex(t, "e notes.txt")
    t.press("x")
    ex(t, "bd")
    assert "notes.txt has unsaved changes" in t.screen()
    t.press("y")
    assert [b.name for b in t.model.buffers] == ["main.py"] and t.model.active == 0
    ex(t, "bd")
    assert [b.name for b in t.model.buffers] == ["[new]"]


def test_project_search_lists_hits_and_opens_one(editor):
    t, root = editor
    t.press("ctrl+f").type("notes").press("enter")
    assert t.model.results and len(t.model.hits) == 2 and "2 matches for 'notes'" in t.screen()
    assert t.focus == ("hits",)
    t.press("down", "enter")
    assert t.model.current.path == root / "notes.txt" and t.model.current.editor.position[0] == 1
    assert t.focus == ("buffers", 0, "editor")
    t.press("f4")
    assert not t.model.results
    ex(t, "grep zzz")
    assert any("no match" in m for m in t.toasts)


def test_go_to_line_numbers_and_overview(editor):
    t, _root = editor
    ex(t, "e notes.txt")
    t.press("ctrl+g").type("2").press("enter")
    assert t.model.current.editor.position[0] == 1
    t.press("ctrl+g").type("two").press("enter")
    assert any("not a line number" in m for m in t.toasts)
    t.press("f2")
    assert t.model.relative and "relative" in t.screen()
    ex(t, "set nornu")
    assert not t.model.relative
    t.click(("overview", 1))
    assert t.model.current.editor.position[0] == 0


def test_file_tree_opens_files(editor):
    t, root = editor
    t.press("ctrl+b")
    assert t.model.tree is not None and t.focus == ("tree",) and "main.py" in t.screen()
    rows = [n.node.label for n in t.model.tree.rows]
    t.press(*["down"] * rows.index("notes.txt"), "enter")
    assert t.model.current.path == root / "notes.txt" and t.focus == ("buffers", 0, "editor")
    t.press("ctrl+b")
    assert t.model.tree is None


def test_undo_history_goes_back_steps(editor):
    t, _root = editor
    ex(t, "e notes.txt")
    t.press("x", "x", "x")
    assert t.model.current.editor.text.startswith("es")
    t.press("f3")
    assert "Undo history of notes.txt" in t.screen() and "2 back" in t.screen()
    t.type("2 back").press("enter")
    assert t.model.current.editor.text.startswith("otes")


def test_resize_fits_the_editor_and_the_last_line_is_the_info_line(editor):
    t, _root = editor
    t.resize(100, 40)
    lines = t.screen().split("\n")[:40]
    assert t.model.current.editor.rows == 36 and "NORMAL" in lines[-1] and "1:1" in lines[-1]  # one line


@pytest.mark.parametrize("size", [(60, 20), (80, 24), (120, 40)])
def test_the_position_shows_whole_and_shift_l_goes_to_the_last_line_on_screen(editor, size):
    t, root = editor
    (root / "long.py").write_text("\n".join(f"line{i} = {i}" for i in range(1, 201)))
    t.resize(*size)
    ex(t, "e long.py")
    top = t.screen()
    t.press("L")
    assert t.model.current.editor.position[0] + 1 == size[1] - 4
    assert f"line{size[1] - 4} =" in top and "line1 =" in t.screen()  # it was on screen and nothing scrolled
    ex(t, "120")
    t.press("$")
    last = t.screen().rstrip().split("\n")[-1]
    assert "python · 200 lines · 60%" in last and "120:13" in last and "f1 keys" in t.screen()


def test_f1_lists_every_key_and_filters_them(editor):
    t, _root = editor
    t.resize(60, 20)
    t.press("f1").type("wrap")
    assert "wrap long lines" in t.screen()
    t.press("enter")
    assert t.dialog is None and t.focus == ("buffers", 0, "editor")


def test_errors_are_told_in_plain_words(editor):
    t, root = editor
    (root / "pkg").mkdir()
    (root / "latin.txt").write_bytes(b"caf\xe9")
    for line, reason in (("e pkg", "pkg is a folder"), ("e latin.txt", "latin.txt is not UTF-8 text"),
                         ("w pkg", "pkg is a folder"), ("w nowhere/a.txt", "there is no folder"),
                         ("e", ":e needs a path"), ("grep", ":grep needs a text"), ("set foo", ":set takes wrap")):
        ex(t, line)
        assert reason in t.toasts[-1] and "Error" not in t.toasts[-1] and t.dialog is None, t.toasts[-1]


def test_a_new_file_joins_the_finder(editor):
    t, _root = editor
    ex(t, "e fresh.py")
    assert "is new or empty" in t.screen()
    t.press("i").type("x").press("esc")
    ex(t, "w")
    t.press("ctrl+p").type("fresh")
    assert "1/4" in t.screen()


def test_a_project_without_files_says_so(tmp_path):
    model, init = commands.start(tmp_path)
    t = Tester(App(model, update, view, init=init, keys=AppKeys(quit=())), (80, 24), cmds=True)
    t.press("ctrl+p")
    assert "no files in" in t.toasts[-1]


def test_space_lists_what_the_next_key_does_until_it_is_pressed(editor):
    t, _root = editor
    assert "─ Space ─" not in t.screen()
    t.press(" ")
    screen = t.screen()
    assert "─ Space ─" in screen and "Find a file" in screen and "Write the buffer" in screen
    t.press("esc")
    assert "─ Space ─" not in t.screen()  # another key ends the wait


def test_the_command_prompt_lists_the_commands_and_explains_the_one_being_typed(editor):
    t, _root = editor
    t.press(":")
    assert "grep" in t.screen() and "bd" in t.screen()
    t.type("gr")
    assert "Search the project: :grep text" in t.screen()
    t.press("tab")
    assert t.model.current.editor.prompt.value == "grep"


def test_overview_shows_the_visible_part_and_the_matches():
    from editor.view import MARK, THUMB, TRACK, Overview

    from tuitela.render.node import render_to_string
    from tuitela.widgets.editor.modal import ModalEditorState
    from tuitela.widgets.editor.view import ModalEditor

    text = "\n".join("needle" if i == 85 else "hay" for i in range(100))
    editor = ModalEditor(ModalEditorState().load(text).set(search="needle", highlight=True))
    editor.shown = (0, 10)  # what the editor drawn beside it shows
    column = render_to_string(Overview(editor), 1, 11).split("\n")
    assert column[0] == THUMB and column[5] == TRACK and column[9] == MARK


def test_windows_line_endings_survive_an_edit(editor):
    t, root = editor
    path = root / "dos.txt"
    path.write_bytes(b"one\r\ntwo\r\n")
    ex(t, "e dos.txt")
    t.type("AX").press("esc")
    ex(t, "w")
    assert path.read_bytes() == b"oneX\r\ntwo\r\n" and "\r" not in t.screen()


def test_a_file_changed_on_disk_is_not_written_over_without_asking(editor):
    t, root = editor
    ex(t, "e main.py")
    t.press("x")
    (root / "main.py").write_text("print('from elsewhere')\n")
    ex(t, "w")
    assert "changed on disk" in t.screen() and "elsewhere" in (root / "main.py").read_text()
    t.press("esc")
    assert t.model.current.editor.dirty and "elsewhere" in (root / "main.py").read_text()
    ex(t, "wa")
    t.click("yes")
    assert (root / "main.py").read_text() == "rint('hi')\n" and not t.model.dirty
    t.press("x")
    ex(t, "w")  # what the editor wrote itself is not a change from elsewhere
    assert (root / "main.py").read_text() == "int('hi')\n"


def test_quitting_after_a_save_that_was_not_made_is_forgotten(editor):
    t, root = editor
    ex(t, "e main.py")
    t.press("x")
    (root / "main.py").write_text("print('from elsewhere')\n")
    ex(t, "q")
    t.click(("option", 0)).press("esc")  # save all and quit; then: do not overwrite
    assert t.running and not t.model.quit_after_write


def test_e_bang_reads_the_file_again(editor):
    t, root = editor
    ex(t, "e notes.txt")
    t.press("j", "x")
    (root / "notes.txt").write_text("new\nnotes\n")
    ex(t, "e!")
    assert t.model.current.editor.text == "new\nnotes\n" and not t.model.current.editor.dirty
    assert t.model.current.editor.position[0] == 1
    t.press("x")
    ex(t, "w")
    assert (root / "notes.txt").read_text() == "new\notes\n"


def test_wq_over_a_file_changed_on_disk_quits_once_it_is_written(editor):
    t, root = editor
    ex(t, "e main.py")
    t.press("x")
    (root / "main.py").write_text("print('from elsewhere')\n")
    ex(t, "wq")
    assert t.running
    t.click("yes")
    assert not t.running and (root / "main.py").read_text() == "rint('hi')\n"
