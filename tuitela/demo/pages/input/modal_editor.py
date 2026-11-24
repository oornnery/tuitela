"""Modal editor: a Vim-like buffer with sample code; `:w` and `:q` only say what an app would do."""

from __future__ import annotations

from .... import Click, Help, Key, Model, Paste, Update, col
from ....widgets.modal_editor import ModalEditor, ModalEditorState
from ...page import Ctx, Page

SAMPLE = '''def greet(name: str) -> str:
    """Say hello to someone."""
    message = f"hello, {name}!"
    return message


for who in ("ada", "linus", "grace"):
    print(greet(who))
'''
KEYS = (("i a o", "insert"), ("esc", "normal"), ("hjkl w b", "move"), ("dw dd ci(", "edit"), ("v V", "visual"),
        ("u ctrl+r .", "undo/redo/repeat"), ("/ n *", "search"), (":w :q", "commands"))
SAID = {"w": "would write the buffer to disk", "wq": "would write and quit", "q": "would quit"}


class State(Model):
    editor: ModalEditorState = ModalEditorState(id="modal-editor", rows=12).load(SAMPLE)


def view(s: State, ctx: Ctx):
    return col(ModalEditor(s.editor, language="python", relative=True, focused=ctx.focused, grow=1), Help(KEYS),
               gap=1)


update = Update()


@update.on((Key, Paste, Click))
def ex(s: State, msg):
    cmd = s.editor.command(msg)
    if cmd is None:
        return None
    said = SAID.get(cmd.name, f"no command :{cmd.name} here")
    note = f":{cmd.name}{'!' if cmd.bang else ''} {said}" + (" (forced)" if cmd.bang else "")
    return s.set(editor=s.editor.handle(msg).set(message=note))


update.bind("editor")


PAGE = Page("Modal editor", "Input", "Vim-like modal editing: counts, operators, text objects, visual, : commands",
            view, '''
editor: ModalEditorState = ModalEditorState(id="ed").load(source)    # in the model
cmd = m.editor.command(msg)   # EditorCommand("w", "notes.txt") for ":w notes.txt"
update.bind("editor")   # every mode: normal, insert, visual, command
ModalEditor(m.editor, language="python", relative=True)
''', State(), update, typing=lambda s: True)
