"""Pickers: ready-made dialogs to open and save a file and to pick a folder, a date and a color."""

from __future__ import annotations

from ... import (
    Button,
    Cancelled,
    Click,
    Model,
    Panel,
    Picked,
    Style,
    Text,
    Update,
    col,
    pick_color,
    pick_date,
    pick_file,
    row,
)
from ..page import Ctx, Page

START_COLOR = "#7aa2f7"
SWATCH = " " * 12
LABEL_WIDTH = 9
DIALOGS = {  # tag: (button label, key)
    "file": ("File", "f"),
    "save": ("Save", "s"),
    "folder": ("Folder", "p"),
    "date": ("Date", "d"),
    "color": ("Color", "c"),
}


class State(Model):
    file: str = "—"
    saved: str = "—"
    folder: str = "—"
    day: str = "—"
    color: str = START_COLOR
    last: str = "no dialog opened yet"


def answer(label: str, value: str) -> Text:
    return Text((label.ljust(LABEL_WIDTH), "$muted"), (value, "bold"), wrap=False)


def view(s: State, ctx: Ctx):
    buttons = [Button(f"{label} ({key})", variant="primary", id=tag) for tag, (label, key) in DIALOGS.items()]
    swatch = Text(" " * LABEL_WIDTH, (SWATCH, Style(bg=s.color)), wrap=False)
    return col(
        row(*buttons, gap=2),
        Panel(answer("file", s.file), answer("save", s.saved), answer("folder", s.folder), answer("date", s.day),
              answer("color", s.color), swatch, swatch, title="Latest answers"),
        Text(s.last, style="$muted"),
        Text("a file dropped onto the terminal while the dialog is open is picked right away", style="$muted"),
        gap=1,
    )


def open_dialog(s: State, tag: str):
    match tag:
        case "file":
            return s, pick_file(".", tag="file")
        case "save":
            return s, pick_file(".", tag="save", save=True, name="notes.txt")
        case "folder":
            return s, pick_file(".", tag="folder", only_dirs=True)
        case "date":
            return s, pick_date(tag="date")
    return s, pick_color(s.color, tag="color")


update = Update()


@update.key("f", "s", "p", "d", "c", help="open a dialog")
def by_key(s: State, key):
    return open_dialog(s, next(tag for tag, (_, k) in DIALOGS.items() if k == key.name))


@update.on(Click, target=lambda t: t in DIALOGS)
def by_click(s: State, msg: Click):
    return open_dialog(s, msg.target)


@update.on(Picked, tag=lambda t: t in DIALOGS)
def picked(s: State, msg: Picked) -> State:
    match msg.tag:
        case "file":
            s = s.set(file=msg.value.name)
        case "save":
            s = s.set(saved=f"{msg.value.parent.name}/{msg.value.name} (the demo writes nothing)")
        case "folder":
            s = s.set(folder=str(msg.value))
        case "date":
            s = s.set(day=f"{msg.value:%Y-%m-%d}")
        case "color":
            s = s.set(color=msg.value)
    return s.set(last=f"Picked({msg.tag!r}, …)")


@update.on(Cancelled, tag=lambda t: t in DIALOGS)
def cancelled(s: State, msg: Cancelled) -> State:
    return s.set(last=f"Cancelled({msg.tag!r}): nothing changed")


PAGE = Page("Pickers", "Input", "dialogs to pick a file, folder, date and color", view, '''
return m, pick_file(".", tag="file")          # Picked("file", Path); only_dirs=True
return m, pick_file(".", save=True, name="notes.txt")   # file name; asks before overwriting
return m, pick_date(tag="date")               # Picked("date", date)
return m, pick_color("#7aa2f7", tag="color")  # Picked("color", "#rrggbb")
''', State(), update)
