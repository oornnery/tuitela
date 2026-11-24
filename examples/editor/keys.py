"""The editor's shortcuts. The focused editor gets each key first, so these are keys its normal mode leaves."""

from __future__ import annotations

from tuitela import Click, Resize, Update

from .commands import (
    ask_line,
    ask_search,
    find_file,
    go_to,
    leave,
    save_all,
    show_help,
    show_history,
    toggle_results,
    toggle_tree,
)
from .model import Editor

update = Update()
update.key("ctrl+p", help="find")(find_file)
update.key("ctrl+f", help="search")(ask_search)
update.key("ctrl+b", help="tree")(toggle_tree)
update.key("ctrl+s", help="save all", when="dirty")(save_all)
update.key("f1", help="keys")(show_help)
update.key("ctrl+g")(ask_line)  # these four are listed by f1, the footer has no room for them
update.key("f3")(show_history)
update.key("f4", when="hits")(toggle_results)


@update.key("f2")
def toggle_relative(m: Editor) -> Editor:
    return m.set(relative=not m.relative)


@update.key("f5", help="wrap")
def toggle_wrap(m: Editor) -> Editor:
    return m.set(wrap=not m.wrap)


@update.key("ctrl+q", help="quit")
def quit_key(m: Editor):
    return leave(m)


update.key("ctrl+c")(quit_key)


@update.on(Click, target=("overview", int))
def overview_click(m: Editor, msg: Click):
    return go_to(m, msg.target[1])


@update.on(Resize)
def resized(m: Editor, msg: Resize) -> Editor:
    return m.set(height=msg.height).fitted()
