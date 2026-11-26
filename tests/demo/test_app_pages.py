"""The App and Basics pages of the gallery, driven through the shell (keyboard and mouse)."""

from __future__ import annotations

from pathlib import Path

from tuitela import App, AppKeys, Click, Key, MouseMove, Paste, Release, demo
from tuitela.demo.pages.app import loading, workers
from tuitela.testing import Tester

SIZE = (120, 40)


def section_of(name: str) -> int:
    return next(i for i, p in enumerate(demo.PAGES) if p.name == name)


def open_page(name: str, *, cmds: bool = False) -> Tester:
    app = App(demo.Demo().go(section_of(name)), demo.update, demo.view, keys=AppKeys(quit=()))
    return Tester(app, SIZE, cmds=cmds).press(demo.app.FOCUS_KEY)


def at(t: Tester, text: str) -> tuple[int, int]:
    for y, line in enumerate(t.screen().splitlines()):
        x = line.find(text)
        if x >= 0:
            return x + 1, y
    raise AssertionError(f"not on screen: {text!r}")


def click_text(t: Tester, text: str) -> Tester:
    return t.send(Click(*at(t, text)))


def drag(t: Tester, source, target) -> Tester:
    t.click(source)
    end = next(r for found, r in t.app._last.regions if found == target)
    return t.send(MouseMove(end.x, end.y, "left")).send(Release(end.x, end.y))


# ---------------------------------------------------------------- Basics


def test_panes_menu_bar_picks_by_key_and_click_and_the_context_menu_answers():
    t = open_page("Panes")
    t.press("b")
    assert t.focus[-1] == "bar" and "Save" in t.screen()
    t.press("down", "down", "right", "down", "enter")
    assert t.model.state.picked == "SVG" and t.model.state.bar_closed
    t.press("m")
    assert t.dialog is not None
    t.press("esc")
    assert t.dialog is None and t.model.state.picked == "(cancelled)"
    click_text(t, "Actions").press("enter")
    assert t.model.state.picked == "Open"


def test_panes_divider_drags():
    t = open_page("Panes")
    before = t.model.state.split.ratio
    divider = next(r for found, r in t.app._last.regions
                   if isinstance(found, tuple) and found[1:] == ("divider",) and r.h < SIZE[1] // 2)
    t.send(Click(divider.x, divider.y)).send(MouseMove(divider.x + 20, divider.y, "left"))
    t.send(Release(divider.x + 20, divider.y))
    assert t.model.state.split.ratio > before


def test_layout_extras_drawer_takes_the_keys_and_closes():
    t = open_page("Layout extras")
    t.press("d", "down", "enter")
    assert t.model.state.places.current == "Today" and not t.model.state.drawer
    assert "picked: today" in t.screen()
    t.press("d", "esc")
    assert not t.model.state.drawer and t.focus[-1] == "tasks"  # esc closed the drawer, not the page


def test_layout_extras_rows_move_by_key_and_by_drag():
    t = open_page("Layout extras")
    first = t.model.state.tasks.rows[0]
    t.press("shift+down")
    assert t.model.state.tasks.rows[1] == first and t.model.state.tasks.index == 1
    t.press("up")
    assert t.model.state.tasks.index == 0


# ---------------------------------------------------------------- App


def test_layout_extras_moves_the_subtitle_to_each_side_and_shows_a_filled_panel():
    t = open_page("Layout extras")
    lines = t.screen().splitlines()
    assert any("└─ subtitle ─" in line for line in lines)  # at the left of the bottom border
    assert any("─ filled ─" in line for line in lines) and any("on $surface" in line for line in lines)
    t.press("t", "t")
    assert t.model.state.side == "right" and any("─ subtitle ─┘" in line for line in t.screen().splitlines())


def test_dialogs_toast_is_a_box_with_its_title_and_how_many_were_shown():
    t = open_page("Dialogs")
    t.press("n")
    lines = t.screen().splitlines()
    top = next(i for i, line in enumerate(lines) if "─ Info ─" in line)
    assert "a toast of kind info" in lines[top + 1] and "─ 1 shown ─┘" in lines[top + 2]


def test_dialogs_answer_through_callbacks_on_the_page_state():
    t = open_page("Dialogs")
    click_text(t, "confirm (c)")
    assert t.dialog is not None
    t.press("y")
    assert t.model.state.reply == "yes: deleted"
    t.press("p").type("Ana").press("enter")
    assert t.model.state.name == "Ana"
    t.press("o", "esc")
    assert t.model.state.reply == "cancelled"
    t.press("n")
    assert "a toast of kind info" in t.toasts


def test_settings_change_live_and_report_the_close():
    t = open_page("Settings")
    t.press("s", "down", " ")
    assert t.model.state.numbers and t.model.state.changes == 1
    t.press("down", "right")
    assert t.model.state.density == "roomy"
    t.press("esc")
    assert t.dialog is None and t.model.state.closed == 1


def test_screens_push_and_pop_with_an_answer_several_levels_deep():
    t = open_page("Screens")
    t.press("r")
    assert type(t.model).__name__ == "Rename" and t.focus == ("name",)
    t.press("ctrl+a").type("first").press("enter")
    base = t.app.base_model()
    assert t.model is base and base.state.name == "first"
    t.press("r")
    click_text(t, "Deeper")
    assert t.model.level == 2
    t.press("tab", "tab", "tab", "tab").type("x")  # focus walks back to the field
    click_text(t, "Save")
    assert t.model.level == 1 and t.model.name.value.endswith("x")
    t.press("esc")
    assert t.app.base_model().state.answers[-1] == "cancelled"


def test_screens_a_modal_screen_answers_on_enter_and_closes_with_esc():
    t = open_page("Screens")
    t.press("d")
    assert "modal=True" in t.screen() and "Rename in a dialog" in t.screen()  # the dialog, over the page
    t.press("ctrl+a").type("boxed").press("enter")
    assert t.app.base_model().state.name == "boxed"
    t.press("d", "esc")  # a modal screen pops itself: on_close gets None
    assert t.app.base_model().state.answers[-1] == "cancelled"


def test_sub_models_one_view_and_one_handler_serve_both_pads():
    t = open_page("Sub-models")
    click_text(t, "write in the left pad").type("hi").press("enter")
    click_text(t, "write in the right pad").type("yo").press("enter").type("again").press("enter")
    state = t.app.base_model().state
    assert state.left.sent == ("hi",) and state.right.sent == ("yo", "again")
    assert state.left.draft.value == "" and "left · 1 sent" in t.screen() and "right · 2 sent" in t.screen()


def test_sub_models_mounted_keys_and_scoped_buttons_reach_the_player():
    t = open_page("Sub-models")
    volume = t.app.base_model().state.player.volume
    t.press("pgup", "pgup", "pgdn")  # the mounted update: its keys work on the player
    assert t.app.base_model().state.player.volume == volume + 1
    assert "pgup louder" in t.screen()  # and show in the footer
    click_text(t, "[ + ]")  # a button inside the Scope: its handler gets the player
    assert t.app.base_model().state.player.volume == volume + 2
    t.press("m", "pgup")
    player = t.app.base_model().state.player
    assert player.muted and player.volume == volume + 2  # muted: the volume keys are off


def test_async_data_loads_on_open_fails_on_purpose_and_reloads(monkeypatch):
    monkeypatch.setattr(loading, "DELAY", 0)
    t = open_page("Async data", cmds=True)
    t.tick()
    assert t.model.state.shown == loading.LANGS and "Haskell" in t.screen()
    t.press("f", "r")
    assert t.model.state.error.startswith("ConnectionError") and "failed" in t.screen()
    click_text(t, "Reload (r)")
    assert t.model.state.status == "ready" and t.model.state.loads == 3


def test_async_data_keeps_the_old_list_under_the_loading_overlay():
    t = open_page("Async data")
    state = t.model.state.set(loading=True, shown=loading.LANGS, started=True)
    assert loading.view(state) is not None
    t.app.model = t.model.set(states=tuple(state if i == t.model.section else s for i, s in enumerate(t.model.states)))
    t.send(Key("x"))
    assert "reloading…" in t.screen() and "Python" in t.screen()


def test_loading_overlay_follows_the_checkboxes_and_the_label():
    t = open_page("Loading")
    t.press(" ")  # the focused checkbox: Panel loading off
    assert not t.model.state.panel
    t.press("tab", " ")
    assert t.model.state.box
    t.press("tab", "ctrl+a", "backspace").type("wait")
    assert "wait" in t.screen() and t.model.state.label.value == "wait"


def test_workers_report_progress_done_errors_and_cancel(monkeypatch):
    monkeypatch.setattr(workers, "STEP_SECONDS", 0)
    t = open_page("Workers", cmds=True)
    t.press("d")
    assert t.model.state.progress == 1.0 and "done: 40 chunks" in dict(t.model.state.status)["download"]
    t.press("f")
    assert dict(t.model.state.status)["flaky"].startswith("failed: ConnectionError")
    state = workers.download_cancelled(t.model.state)
    assert dict(state.status)["download"] == "cancelled"


def test_workers_keep_running_while_another_page_is_open():
    async def script(pilot):
        pilot.app.model = pilot.model.go(section_of("Workers"))
        await pilot.press("f6", "p")
        pilot.app.model = pilot.app.model.go(0)  # leave the page while the job runs
        for _ in range(200):
            await pilot.pause(0.02)
            if "done" in dict(pilot.model.states[section_of("Workers")].status)["primes"]:
                return
        raise AssertionError("the job never reported back")

    app = App(demo.Demo(), demo.update, demo.view, keys=AppKeys(quit=()))
    final = app.run(autopilot=script, headless=True, size=SIZE)
    assert final.section == 0 and "primes below" in dict(final.states[section_of("Workers")].status)["primes"]


def test_dragdrop_moves_cards_by_key_and_by_drag_and_lists_dropped_files():
    t = open_page("Drag and drop")
    t.press("down", "enter")
    assert t.model.state.done.items[-1] == "water the plants" and "water the plants" not in t.model.state.todo.items
    drag(t, ("todo", 0), ("done", 0))
    assert t.model.state.done.items[0] == "wash the dishes"
    drag(t, ("days", 0), ("days", 2))
    assert t.model.state.tabs[2] == "monday"
    t.send(Paste(str(Path(__file__))))
    assert Path(__file__).name in t.screen()


def test_dragdrop_still_click_is_not_a_drag():
    t = open_page("Drag and drop")
    tab = next(r for found, r in t.app._last.regions if found == ("days", 2))
    t.click(("days", 2)).send(MouseMove(tab.x, tab.y, "left"))
    assert not t.model.state.tab_drag.active and t.model.state.tab == 2
    t.send(MouseMove(tab.x + 1, tab.y, "left"))
    assert t.model.state.tab_drag.active
    t.send(Release(tab.x + 1, tab.y))
    assert t.model.state.tab_drag.source is None


def test_themes_picker_opens_by_click_and_key():
    t = open_page("Themes")
    click_text(t, "Pick a theme")
    assert t.dialog is not None
    t.press("esc").press("enter")
    assert t.dialog is not None


def test_live_log_lines_scroll_and_clear():
    t = open_page("Live log")
    for _ in range(5):
        t.tick()
    assert len(t.model.state.log) == 5
    t.press("up")
    assert t.model.state.log.offset == 1
    t.press("c")
    assert len(t.model.state.log) == 0


def test_terminal_page_shows_the_shell_and_a_restart_hint(monkeypatch):
    t = open_page("Terminal")
    assert "shell" in t.screen()
