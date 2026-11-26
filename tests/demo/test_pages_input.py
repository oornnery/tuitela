"""The Input pages of the gallery, each run on its own: keyboard and mouse reach every widget."""

from datetime import date

from tuitela.demo.pages.input import (
    autocomplete,
    buttons,
    choices,
    controls,
    declarative,
    editing,
    extras,
    fields,
    form,
    modal,
    pairs,
    pickers,
    validation,
)


def test_form_types_q_selects_and_saves_with_a_toast(open_page):
    t = open_page(form.PAGE)
    t.type("Ana q")
    assert t.model.name.value == "Ana q"  # q in the field is text
    t.press("tab").type("notes").press("esc")  # tab indents in the notes; esc leaves them
    assert t.model.notes.value == "notes" and t.focus == ("active",)
    t.press(" ", "tab", "enter", "down", "enter")
    assert not t.model.active and t.model.mode.value == "manual"
    t.press("tab", "tab", "enter")
    assert t.toasts[-1] == "accept the terms" and t.focus == ("save",)
    t.press("shift+tab", " ", "tab", "enter")
    assert t.model.agree and t.toasts[-1] == "Ana q saved (manual)"


def test_fields_mask_formats_and_unmask_gives_the_digits(open_page):
    t = open_page(fields.PAGE)
    t.type("hi").press("tab").type("x").press("tab").type("11987654321")
    assert t.model.fields[0].value == "hi" and t.model.fields[1].value == "secretx"
    assert t.model.phone.value == "(11) 98765-4321" and "unmask: 11987654321" in t.screen()
    t.press("tab", "tab").type("q").press("esc")  # a TextArea keeps tab; esc moves on
    assert t.model.fields[2].value.endswith("    q") and t.focus == ("fields", 3)


def test_validation_filters_and_errors(open_page):
    t = open_page(validation.PAGE)
    t.press("tab").type("12a345678999")
    assert t.model.fields[1].value == "12345678" and "8/8" in t.screen()  # digits only, up to 8
    assert "invalid e-mail" in t.screen()


def test_editing_find_selects_and_copy_sends_to_clipboard(open_page):
    t = open_page(editing.PAGE)
    t.press("esc", "enter")
    assert t.focus == ("query",) and t.model.text.selected_text == "study"
    t.press("alt+c")
    assert t.app.copied == "study" and "copied" in t.toasts[-1]
    t.press("shift+enter")
    assert t.model.text.selected_text == "study" and t.model.text.selection[0] > len(editing.SAMPLE) // 2  # wraps


def test_modal_editor_commands_registers_marks_macros_and_block(open_page):
    t = open_page(modal.PAGE, (100, 30))
    t.press("d", "w")
    assert t.model.editor.text.startswith("greet(name")
    t.type(":w").press("enter")
    assert "would write the buffer to disk" in t.screen()
    t.type(":q!").press("enter")
    assert "(forced)" in t.screen()
    t.type('"byy').type("mc")
    assert '"b ' in t.screen() and "'c line 1" in t.screen()
    t.type("qd")
    assert "recording @d" in t.screen()
    t.type("jq").press("ctrl+v")
    assert "recording" not in t.screen() and "visual-block" in t.screen()


def test_autocomplete_picks_by_key_and_by_click(open_page):
    t = open_page(autocomplete.PAGE)
    t.type("Acc").press("down", "enter")
    assert t.model.header.value == "Accept-Charset" and t.model.picked == "Accept-Charset"
    t.press("tab").type("pyt").press("enter")
    assert t.model.lang.value == "Python" and "last picked: Python" in t.screen()


def test_controls_slider_tags_and_breadcrumbs(open_page):
    t = open_page(controls.PAGE)
    t.press("right", "tab", "left", "tab").type("go").press("enter", "tab", "left", "enter")
    assert t.model.volume == 45 and t.model.brightness == 0.65
    assert t.model.tags.tags == ("python", "tui", "go") and t.model.crumb == 2
    t.press("r")
    assert t.model.crumb == len(controls.PATH) - 1


def test_choices_radio_multi_stepper_and_tabs(open_page):
    t = open_page(choices.PAGE)
    t.press("down", "tab", "down", " ", "tab", "right")
    assert t.model.size == "medium" and t.model.langs.chosen == {0, 1} and t.model.step == 1
    t.press("tab", "enter", "tab", "tab", "delete")
    assert t.model.step == 0 and t.model.tabs == choices.FILES[1:]
    t.press("r")
    assert t.model.tabs == choices.FILES


def test_key_value_editor_turns_rows_off_and_reports_changes(open_page):
    t = open_page(pairs.PAGE)
    assert "Authorization" not in dict(t.model.headers.pairs())
    t.press("shift+tab", " ")  # from the first value cell back to the check box
    assert ("Accept", "application/json") not in t.model.headers.pairs() and t.model.changes == 1


def test_pickers_answer_through_callbacks(open_page):
    t = open_page(pickers.PAGE)
    t.press("d")
    assert t.dialog is not None
    t.press("enter")
    assert t.model.day == f"{date.today():%Y-%m-%d}" and t.model.day in t.screen()
    t.press("c", "esc")
    assert t.model.last == "on_cancel(m): nothing changed"
    t.press("enter")  # the focused button (File) opens its dialog
    assert t.dialog is not None


def test_forms_extra_submits_and_marks_the_lines_of_a_node(open_page):
    t = open_page(declarative.PAGE, (112, 34))
    t.type("Ada").press("tab").type("ada@example.com").press("enter", "right", "tab", " ", "tab", " ", "enter")
    assert t.model.sent == "name=Ada, email=ada@example.com, plan=pro, extras=backups, terms=True"
    assert t.toasts[-1] == "welcome, Ada"
    t = open_page(declarative.PAGE, (112, 34))
    t.press("shift+tab", "down", "right", "down", "right", "down", "down", "enter")  # out of the form: the tree
    assert t.model.lines == (5, 5) and "▌" in t.screen()  # a leaf picked: its line is marked


def test_buttons_variant_key_goes_through_every_variant_and_presses_with_it(open_page):
    t = open_page(buttons.PAGE)
    assert " Primary " in t.screen() and "[ Primary ]" not in t.screen()  # focused: filled, no brackets
    t.press("enter")
    assert t.model.last == "primary" and t.model.presses == 1
    for variant in (*buttons.VARIANTS[2:], *buttons.VARIANTS[:2]):
        t.press("v")
        assert t.model.variant == variant and f'variant="{variant}"' in t.screen()
    t.press("tab")  # the focus away: the plain button shows its brackets
    assert "[ Primary ]" in t.screen()
    t.press("shift+tab", " ")  # space presses too
    assert t.model.last == "primary" and t.model.presses == 2


def test_buttons_solid_key_drops_the_brackets_of_the_button_and_the_checkbox(open_page):
    t = open_page(buttons.PAGE).press("tab")
    assert "[ Primary ]" in t.screen() and "[ ] I accept the terms" in t.screen()
    t.press("s")
    assert t.model.solid and "solid=True" in t.screen()
    assert "[ Primary ]" not in t.screen() and " Primary " in t.screen()  # a block of color, focused or not
    t.click("agree")
    assert t.model.agree and " ✓  I accept the terms (solid=True)" in t.screen()


def test_choices_solid_key_switches_the_radio_group_stepper_and_tabs(open_page):
    t = open_page(choices.PAGE)
    assert "(●) small" in t.screen() and "─ RadioGroup(solid=False)" in t.screen()
    t.press("s")
    assert t.model.solid and " ●  small" in t.screen() and "(●) small" not in t.screen()
    assert "Stepper(solid=True)" in t.screen() and "solid=True (" in t.screen()
    t.press("down")
    assert t.model.size == "medium" and " ●  medium" in t.screen()


def test_buttons_share_one_handler_through_value(open_page):
    t = open_page(buttons.PAGE)
    t.click(("remove", 1))
    assert t.model.fruits == ("apple", "grape") and t.model.last == "removed banana"
    t.click(("remove", 0)).click(("remove", 0))
    assert t.model.fruits == () and "Restore" in t.screen()
    t.press("r")
    assert t.model.fruits == buttons.FRUITS


def test_buttons_page_toggles_and_the_clickable_keeps_the_focus(open_page):
    t = open_page(buttons.PAGE)
    focus = t.focus
    t.click("hand")
    assert t.model.last == "the hand (a Clickable)" and t.focus == focus  # a Clickable never takes the focus
    t.click("agree").click("notify")
    assert t.model.agree and not t.model.notify


def test_autocomplete_rows_of_your_own_follow_the_text_and_tab_completes(open_page):
    t = open_page(autocomplete.PAGE)
    t.click("draft").type("/t")
    assert [row[0] for row in t.model.rows][:2] == ["/tasks", "/theme"] and "/theme" in t.screen()
    t.press("down", "tab")  # the page's update moves the mark and completes: the widget only draws the rows
    assert t.model.draft.value == "/theme" and t.model.menu == 0
    t.press(*("backspace",) * 5).type("tm")  # "/tm": the letters in order
    assert [row[0] for row in t.model.rows] == ["/theme"]
    t.press("tab", "enter")
    assert t.model.ran == "/theme" and t.model.draft.value == ""


def test_input_extras_calendars_are_drawn_without_arrows(open_page):
    screen = open_page(extras.PAGE).screen()
    assert screen.count("january 2026") == 2 and "«" not in screen and "›" not in screen


def test_input_extras_fields_tell_the_page_what_changed(open_page):
    t = open_page(extras.PAGE)
    t.click("notes").type("x")
    assert t.model.last.startswith("TextArea on_change:")
    t.click("tags").type("docs").press("enter")
    assert t.model.last == "Tags on_change: python, tui, docs"
    t.click("mode").press("down", "enter")  # the click opened the dropdown
    assert t.model.last == "Select on_change: manual"


def test_input_extras_editor_wraps_and_has_no_numbers_or_status_line(open_page):
    t = open_page(extras.PAGE, (100, 40))
    screen = t.screen()
    assert "NORMAL" not in screen  # status=False
    first = next(line for line in screen.splitlines() if "A long line" in line)
    assert first.split("A long line")[0].strip(" │") == ""  # line_numbers=False: the text starts the row
    assert "end of it." in screen and "end of it." not in first  # wrap=True: the line goes on in the next row


def test_buttons_link_takes_the_focus_and_presses_like_a_button(open_page):
    t = open_page(buttons.PAGE)
    assert "tuitela on PyPI (a link)" in t.screen()
    t.click("link")
    assert t.model.last == "the link" and t.model.presses == 1


def test_fields_f2_switches_the_look_of_an_input_while_letters_stay_text(open_page):
    t = open_page(fields.PAGE)
    assert t.model.look == "box" and "─ Shell ─" in t.screen()
    t.click("shell").type("ls")
    assert t.model.shell.value == "ls" and t.model.look == "box"  # letters go into the field
    for look in ("underline", "filled", "plain", "box"):
        t.press("f2")
        assert t.model.look == look and f'Input(look="{look}"' in t.screen()
    assert t.model.shell.value == "ls"


def test_fields_f3_switches_the_line_numbers_of_the_text_area(open_page):
    t = open_page(fields.PAGE)
    assert not t.model.numbers and "│ free text" in t.screen()
    t.press("f3")
    assert t.model.numbers and "│ 1 free text" in t.screen() and "line_numbers=True)  (f3" in t.screen()


def test_controls_f2_hides_the_slider_label_and_f3_changes_the_separator(open_page):
    t = open_page(controls.PAGE)
    volume = next(line for line in t.screen().splitlines() if "volume" in line)
    assert volume.rstrip(" │").endswith("40")
    t.press("f2", "f3")
    volume = next(line for line in t.screen().splitlines() if "volume" in line)
    assert not t.model.label and not volume.rstrip(" │").endswith("40")
    assert t.model.separator == " / " and "home / projects / tuitela / demo" in t.screen()
