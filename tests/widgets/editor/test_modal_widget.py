"""ModalEditor: the App routes keys, pastes, clicks and the wheel; ex commands call on_command."""

from tuitela import App, Col, ModalEditor, Model, Panel, Text
from tuitela.core.keys import Click, Scroll
from tuitela.testing import Tester
from tuitela.widgets.editor.modal import HERE, EditorCommand, ModalEditorState


class Notes(Model):
    editor: ModalEditorState = ModalEditorState().load("alpha\nbeta")
    last: EditorCommand | None = None
    saved: int = 0


def run(m: Notes, cmd: EditorCommand) -> Notes:
    return m.set(last=cmd, saved=m.saved + (cmd.name in ("w", "wq")))


def view(m: Notes):
    return Col(Panel(ModalEditor(m.editor, on_command=run, grow=1), title="notes", grow=1), Text("status"))


def editor_app() -> Tester:
    return Tester(App(Notes(), view), (40, 8))


def row_of(t: Tester, line: int):
    return next(rect for target, rect in t.app._last.regions
                if isinstance(target, tuple) and len(target) == 5 and target[0] is HERE and target[1] == line)


def test_keys_edit_with_no_bind_and_ex_commands_call_on_command():
    t = editor_app()
    assert t.focus == ("editor",)  # the only focusable widget has the focus from the first frame
    t.press("j", "x")
    assert t.model.editor.text == "alpha\neta"
    t.type(":w notes.txt").press("enter")
    assert t.model.last == EditorCommand("w", "notes.txt") and t.model.saved == 1
    t.type(":q!").press("enter")
    assert t.model.last == EditorCommand("q", "", True) and t.running  # the app decides what :q does
    t.type(":noh").press("enter")
    assert t.model.last == EditorCommand("q", "", True)  # handled by the editor itself: no callback


def test_q_goes_to_the_editor_and_tab_indents_in_insert_mode():
    t = editor_app()
    t.press("q", "a", "x", "q")  # records a macro: the default quit key does not quit while the editor has focus
    assert t.running and t.model.editor.registers
    t.press("i", "tab", "esc")
    assert t.model.editor.text.startswith("\t") or t.model.editor.text.startswith(" ")
    assert t.focus == ("editor",)


def test_clicks_paste_and_wheel_reach_the_editor_without_an_id():
    t = editor_app()
    rect = row_of(t, 1)
    t.send(Click(rect.x + 2, rect.y))
    assert t.model.editor.position[0] == 1
    t.paste("ZZ")
    assert "ZZ" in t.model.editor.text
    first = row_of(t, 0)
    t.send(Scroll(first.x, first.y, 1))
    assert t.model.editor.position[0] == 1


def test_an_editor_is_wired_even_without_callbacks():
    assert ModalEditor(ModalEditorState()).wired() and not ModalEditor(ModalEditorState()).pin(True).wired()
    assert ModalEditorState().keeps == ("tab",) and len(ModalEditorState().hints) > 0
