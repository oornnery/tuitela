"""The example editor's wrap toggle: f5, `:set wrap` / `:set nowrap`, the info line and the overview bar."""

from editor import commands
from editor.keys import update
from editor.view import THUMB, view

from tuitela import App, Resize
from tuitela.testing import Tester

LONG = "word " * 60  # 300 columns: several rows at 100


def editor(tmp_path) -> Tester:
    (tmp_path / "long.txt").write_text("\n".join([LONG] * 40))
    model, init = commands.start(tmp_path, "long.txt")
    t = Tester(App(model, update, view, quit_on_ctrl_c=False, quit_key=None), (100, 30), cmds=True)
    t.app._spawn(init)
    t.send(Resize(100, 30))
    return t


def thumb_rows(t: Tester) -> int:
    return sum(line.rstrip().endswith(THUMB) for line in t.screen().split("\n"))


def test_f5_and_set_toggle_wrap_with_the_info_line_and_the_overview(tmp_path):
    t = editor(tmp_path)
    assert not t.model.wrap and "nowrap" in t.screen() and "f5 wrap" in t.screen()
    unwrapped = thumb_rows(t)
    t.press("f5")
    assert t.model.wrap and " wrap " in t.screen().replace("·", " ")
    assert " 2 " not in t.screen().split("\n")[3][:4]  # line 1's next row has no number
    assert thumb_rows(t) < unwrapped  # fewer lines on screen: a shorter thumb
    t.type(":set nowrap").press("enter")
    assert not t.model.wrap
    t.type(":set wrap").press("enter")
    assert t.model.wrap and t.toasts == []
