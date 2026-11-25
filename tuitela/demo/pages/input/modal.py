"""Modal editor: a Vim-like buffer with sample code; `:w` and `:q` only say what an app would do."""

from __future__ import annotations

from .... import Col, EditorCommand, Help, ModalEditor, ModalEditorState, Model, Panel, Row, Text
from ...page import Page

SAMPLE = '''def greet(name: str) -> str:
    """Say hello to someone."""
    message = f"hello, {name}!"
    return message


for who in ("ada", "linus", "grace"):
    print(greet(who))
'''
KEYS = (("i a o", "insert"), ("esc", "normal"), ("hjkl w b", "move"), ("dw dd ci(", "edit"),
        ("v V ctrl+v", "visual"), ("u ctrl+r .", "undo/redo/repeat"), ("/ n *", "search"), ('"a ma qa @a', "more"),
        (":w :q", "commands"))
MAX_SHOWN = 22  # characters of a register shown
SIDE_WIDTH = 30
SAID = {"w": "would write the buffer to disk", "wq": "would write and quit", "q": "would quit"}
COMMANDS = tuple((name, f"An app's command: here it only says it {said}.") for name, said in SAID.items())


class State(Model):
    editor: ModalEditorState = ModalEditorState(rows=12).load(SAMPLE)


def run(s: State, cmd: EditorCommand) -> State:
    said = SAID.get(cmd.name, f"no command :{cmd.name} here")
    note = f":{cmd.name}{'!' if cmd.bang else ''} {said}" + (" (forced)" if cmd.bang else "")
    return s.set(editor=s.editor.set(message=note))


def short(text: str) -> str:
    return text.replace("\n", "⏎")[:MAX_SHOWN]


def side(e: ModalEditorState):
    """What lives in the state: registers, marks, the macro being recorded and the mode."""
    recording = f"recording @{e.macro_into}" if e.macro_into else "qa…q records, @a plays"
    last = f" · last @{e.last_macro}" if e.last_macro else ""
    with Col(width=SIDE_WIDTH):
        with Panel(title="registers"):
            for name, text, _ in e.registers:
                yield Text((f'"{name} ', "$primary"), (short(text), "$muted"), wrap=False)
            if not e.registers:
                yield Text("yank or delete something", style="$muted")
        with Panel(title="marks"):
            for name, line, column in e.marks:
                yield Text((f"'{name} ", "$primary"), (f"line {line + 1}, col {column + 1}", "$muted"))
            if not e.marks:
                yield Text("ma sets mark a, 'a jumps", style="$muted")
        with Panel(title="macros"):
            yield Text(recording + last, style="$muted")
        with Panel(title="mode (v V ctrl+v)"):
            yield Text(e.mode, style="$muted")


def view(s: State):
    with Col(gap=1):
        with Row(gap=1, grow=1):
            yield ModalEditor(s.editor, on_command=run, language="python", relative=True, commands=COMMANDS,
                              grow=1)
            yield from side(s.editor)
        yield Help(KEYS)


PAGE = Page("Modal editor", "Input", "Vim-like modal editing: counts, operators, text objects, visual and block, "
            "registers, marks, macros, : commands", view, '''
editor: ModalEditorState = ModalEditorState().load(source)       # in the model
ModalEditor(m.editor, on_command=run, language="python", relative=True)
ModalEditor(m.editor, commands=[("w", "Write the buffer")])   # listed while typing :
def run(m, cmd): ...          # EditorCommand("w", "notes.txt") for ":w notes.txt"
m.editor.registers    m.editor.marks    m.editor.macro_into    # all in the state
''', State())
