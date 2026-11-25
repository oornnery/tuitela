"""Pickers: ready-made dialogs to open and save a file and to pick a folder, a date and a color."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from .... import Button, Col, Model, Panel, Style, Text, Update, Wrap, pick_color, pick_date, pick_file
from ...page import Page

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


def view(s: State):
    swatch = Text(" " * LABEL_WIDTH, (SWATCH, Style(bg=s.color)), wrap=False)
    with Col(gap=1):
        with Wrap(gap=2, line_gap=1):
            for tag, (label, key) in DIALOGS.items():
                yield Button(f"{label} ({key})", variant="primary", on_click=open_dialog, value=tag)
        with Panel(title="Latest answers"):
            yield answer("file", s.file)
            yield answer("save", s.saved)
            yield answer("folder", s.folder)
            yield answer("date", s.day)
            yield answer("color", s.color)
            yield swatch
            yield swatch
        yield Text(s.last, style="$muted")
        yield Text("a file dropped onto the terminal while the dialog is open is picked right away", style="$muted")


def file_picked(s: State, path: Path) -> State:
    return s.set(file=path.name, last="on_pick(m, Path)")


def save_picked(s: State, path: Path) -> State:
    return s.set(saved=f"{path.parent.name}/{path.name} (the demo writes nothing)", last="on_pick(m, Path)")


def folder_picked(s: State, path: Path) -> State:
    return s.set(folder=str(path), last="on_pick(m, Path)")


def date_picked(s: State, day: date) -> State:
    return s.set(day=f"{day:%Y-%m-%d}", last="on_pick(m, date)")


def color_picked(s: State, color: str) -> State:
    return s.set(color=color, last="on_pick(m, '#rrggbb')")


def cancelled(s: State) -> State:
    return s.set(last="on_cancel(m): nothing changed")


def open_dialog(s: State, tag: str):
    match tag:
        case "file":
            return s, pick_file(".", on_pick=file_picked, on_cancel=cancelled)
        case "save":
            return s, pick_file(".", save=True, name="notes.txt", on_pick=save_picked, on_cancel=cancelled)
        case "folder":
            return s, pick_file(".", only_dirs=True, on_pick=folder_picked, on_cancel=cancelled)
        case "date":
            return s, pick_date(on_pick=date_picked, on_cancel=cancelled)
    return s, pick_color(s.color, on_pick=color_picked, on_cancel=cancelled)


update = Update()


@update.key("f", "s", "p", "d", "c", help="open a dialog")
def by_key(s: State, key):
    return open_dialog(s, next(tag for tag, (_, k) in DIALOGS.items() if k == key.name))


PAGE = Page("Pickers", "Input", "dialogs to pick a file, folder, date and color", view, '''
return m, pick_file(".", on_pick=opened)          # opened(m, Path); only_dirs=True
return m, pick_file(".", save=True, name="notes.txt", on_pick=saved)   # asks first
return m, pick_date(on_pick=dated, on_cancel=cancelled)     # dated(m, date)
return m, pick_color("#7aa2f7", on_pick=colored)            # colored(m, "#rrggbb")
''', State(), update)
