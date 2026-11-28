"""Visual pass: shadows, themes, color fallback, dimmed panel, links and theme picker."""

from datetime import date

import pytest

from tuitela import App, Click, Code, MouseMove, Update, look
from tuitela.core.keys import Key
from tuitela.layout.box import Panel
from tuitela.layout.overlay import Layers, Modal
from tuitela.render.anim import blend
from tuitela.render.buffer import Buffer, diff
from tuitela.render.export import to_svg
from tuitela.render.geometry import Rect
from tuitela.render.node import Text, render, render_to_string
from tuitela.render.style import BOLD, DIM, Style, cell_link, cell_style, color_sgr, detect_color_mode, safe_link
from tuitela.render.syntax import highlight_line
from tuitela.render.theme import THEMES
from tuitela.testing import Tester
from tuitela.widget import Copies
from tuitela.widgets.data.markdown import Markdown
from tuitela.widgets.dialogs.theme import ThemePicker
from tuitela.widgets.input.calendar import Calendar, CalendarState
from tuitela.widgets.input.select import Dropdown

BG = "#646464"  # 100, 100, 100


def _lum(hex_color: str) -> float:
    def channel(v: str) -> float:
        c = int(v, 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    h = hex_color[1:]
    r, g, b = (channel(h[i : i + 2]) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _rgb_of(code: str | None) -> tuple[int, ...]:
    assert code is not None
    return tuple(int(v) for v in code.split(";")[2:5])


# ---------------------------------------------------------------- shadow


def test_shade_darkens_truecolor_and_dims_the_rest():
    buf = Buffer(2, 1)
    buf.styles[0] = cell_style("#c8c8c8", BG, 0)
    buf.styles[1] = cell_style("red", None, 0)
    buf.shade(Rect(0, 0, 2, 1))
    fg, bg, fl, _ = buf.styles[0]
    assert _rgb_of(fg) < (200, 200, 200) and _rgb_of(bg) < (100, 100, 100)
    assert not fl & DIM
    assert buf.styles[1][2] & DIM


def test_modal_has_shadow_and_can_opt_out():
    base = cell_style("$fg", BG, 0)
    with_shadow = render(Layers(Text(""), Modal("hi", width=10)), 20, 9, base=base)
    without = render(Layers(Text(""), Modal("hi", width=10, shadow=False)), 20, 9, base=base)
    # the window is 10x5, centered in 20x9 with margin 1: it covers x 5..14, y 2..6
    right, below = 3 * 20 + 15, 7 * 20 + 7
    assert _rgb_of(with_shadow.styles[right][1]) < _rgb_of(without.styles[right][1])
    assert _rgb_of(with_shadow.styles[below][1]) < _rgb_of(without.styles[below][1])


def test_backdrop_darkens_colors_instead_of_only_dimming():
    buf = render(Layers(Text(""), Modal("hi", width=10)), 20, 9, base=cell_style("$fg", BG, 0))
    assert _rgb_of(buf.styles[0][1]) < (100, 100, 100)
    plain = render(Layers(Text("x" * 40), Modal("hi", width=10)), 20, 7)
    assert plain.styles[0][2] & DIM  # no truecolor: falls back to DIM


def test_dropdown_has_shadow():
    buf = Buffer(6, 3, cell_style("$fg", BG, 0))
    Dropdown(Text("ab")).render(buf, Rect(0, 0, 3, 1))
    assert _rgb_of(buf.styles[1 * 6 + 1][1]) < (100, 100, 100)  # row below
    assert buf.styles[2 * 6][1] == color_sgr(BG, False)  # outside the shadow
    flat = Buffer(6, 3, cell_style("$fg", BG, 0))
    Dropdown(Text("ab"), shadow=False).render(flat, Rect(0, 0, 3, 1))
    assert flat.styles[1 * 6 + 1][1] == color_sgr(BG, False)


# ---------------------------------------------------------------- themes


def test_new_themes_exist():
    for name in ("rose-pine", "dracula", "kanagawa", "everforest", "solarized-dark", "solarized-light",
                 "catppuccin-latte", "one-dark"):
        assert name in THEMES
    assert len(THEMES) == 13
    assert not THEMES["solarized-light"].dark and not THEMES["catppuccin-latte"].dark


@pytest.mark.parametrize("name", list(THEMES))
def test_theme_contrast_is_readable(name):
    t = THEMES[name]
    assert _contrast(t.fg, t.bg) >= 7, f"{name}: fg"
    assert _contrast(t.muted, t.bg) >= 3, f"{name}: muted"
    assert _contrast(t.primary, t.bg) >= 4.5, f"{name}: primary"


# ---------------------------------------------------------------- color fallback


@pytest.mark.parametrize(("env", "tty", "mode"), [
    ({"COLORTERM": "truecolor", "TERM": "xterm-256color"}, True, "truecolor"),
    ({"COLORTERM": "24bit"}, True, "truecolor"),
    ({"TERM": "xterm-256color"}, True, "256"),
    ({"TERM": "dumb"}, True, "none"),
    ({"TERM": "xterm"}, True, "16"),
    ({"NO_COLOR": "1", "COLORTERM": "truecolor"}, True, "none"),
    ({"NO_COLOR": "", "TERM": "xterm"}, True, "16"),
    ({"TERM": "xterm"}, False, "truecolor"),
    ({"TUITELA_COLOR": "256", "NO_COLOR": "1"}, True, "256"),
    ({"WT_SESSION": "c0ffee"}, True, "truecolor"),  # Windows Terminal sets neither COLORTERM nor TERM
    ({"WT_SESSION": "c0ffee", "NO_COLOR": "1"}, True, "none"),
])
def test_detect_color_mode(env, tty, mode):
    assert detect_color_mode(env, tty) == mode


def test_detect_rejects_unknown_override():
    with pytest.raises(ValueError, match="TUITELA_COLOR"):
        detect_color_mode({"TUITELA_COLOR": "lots"}, True)
    with pytest.raises(ValueError, match="color mode"):
        look.set(colors="lots")  # ty: ignore[invalid-argument-type]


def test_color_downgrade():
    look.set(colors="256")
    assert look.colors == "256"
    assert color_sgr("#ff0000", True) == "38;5;196"
    assert color_sgr("#808080", False) == "48;5;244"
    assert color_sgr("red", True) == "38;5;1"
    look.set(colors="16")
    assert color_sgr("#ff0000", True) == "91"
    assert color_sgr("#000000", False) == "40"
    assert color_sgr("blue", True) == "34"
    assert color_sgr(196, True) == "91"
    look.set(colors="none")
    assert color_sgr("#ff0000", True) is None
    assert "\x1b[0;1m" in diff(None, render(Text("x", style="bold #ff0000"), 1, 1))
    look.set(colors="truecolor")
    assert color_sgr("#ff0000", True) == "38;2;255;0;0"


def test_svg_reads_16_color_codes():
    look.set(colors="16")
    svg = to_svg(render(Text("x", style="#ff0000"), 1, 1))
    assert 'fill="#ff0000"' in svg


# ---------------------------------------------------------------- dimmed panel


def test_panel_dim_blends_content_toward_bg():
    look.set(theme="nord")
    on = render(Panel(Text("hi", style="$fg"), dim=True), 8, 3)
    off = render(Panel(Text("hi", style="$fg")), 8, 3)
    cell = 1 * 8 + 2
    assert off.styles[cell][0] == color_sgr("$fg", True)
    assert on.styles[cell][0] == color_sgr(blend("$fg", "$bg", 0.4), True)
    assert on.styles[0] == off.styles[0]  # the border does not change
    look.set(theme="tokyo-night")


# ---------------------------------------------------------------- links


def test_safe_link_filters_schemes_and_control_chars():
    assert safe_link("https://x.dev/a") == "https://x.dev/a"
    assert safe_link("mailto:a@b.c") == "mailto:a@b.c"
    assert safe_link("http://a\x1b]8;;\x1b\\b\x07") == "http://a]8;;\\b"
    assert safe_link("javascript:alert(1)") is None
    assert safe_link("file:///etc/passwd") is None
    with pytest.raises(ValueError, match="link"):
        Style(link="javascript:alert(1)")
    with pytest.raises(ValueError, match="link"):
        Style(link="https://a\x1bb")


def test_diff_wraps_linked_runs_in_osc8():
    buf = render(Text("a", ("li", Style(link="https://x.dev")), "b"), 4, 1)
    assert cell_link(buf.styles[1]) == "https://x.dev"
    out = diff(None, buf)
    assert "\x1b]8;;https://x.dev\x1b\\li\x1b]8;;\x1b\\" in out
    assert out.count("\x1b]8;;\x1b\\") == 1


def test_markdown_links_are_real_and_safe():
    buf = render(Markdown("[site](https://x.dev) and [bad](javascript:x) and [esc](https://a\x1b[2Jb)"), 40, 1)
    links = {cell_link(st) for st in buf.styles}
    assert links == {None, "https://x.dev", "https://a[2Jb"}
    out = diff(None, buf)
    assert "\x1b[2J" not in out
    svg = to_svg(buf)
    assert '<a href="https://x.dev">' in svg and "javascript" not in svg


# ---------------------------------------------------------------- theme picker


def test_theme_picker_scrolls_with_selection():
    names = list(THEMES)
    top = render_to_string(ThemePicker(0), 70, 30)
    assert names[0] in top and names[10] not in top
    bottom = render_to_string(ThemePicker(12), 70, 30)
    assert f"› {names[12]}" in bottom and names[0] not in bottom
    assert top.count("\n") == bottom.count("\n")


def test_markdown_link_url_with_parentheses_leaves_no_stray_text():
    assert render_to_string(Markdown("[bad](javascript:alert(1)) end"), 30, 1) == "bad end"
    good = render(Markdown("[wiki](https://en.wikipedia.org/wiki/Tela_(disambiguation))"), 30, 1)
    assert good.lines() == ["wiki"] and str(cell_link(good.styles[0])).endswith("(disambiguation)")


def test_date_state_navigates_days_months_years_and_clicks():
    start = CalendarState(date(2024, 1, 31))
    assert start.handle(Key("right")).value == date(2024, 2, 1)
    assert start.handle(Key("up")).value == date(2024, 1, 24)
    assert start.handle(Key("pgdn")).value == date(2024, 2, 29)  # day clamped to the end of the month
    assert start.handle(Key("}")).value == date(2025, 1, 31) and start.handle(Key("{")).value == date(2023, 1, 31)
    assert start.handle(Key("ctrl+pgup")).value == date(2023, 1, 31)
    assert start.click(5).value == date(2024, 1, 5) and start.click("prev-year").value == date(2023, 1, 31)
    assert start.click("next").value == date(2024, 2, 29) and start.click("nothing") == start
    assert not start.handles(Key("x")) and start.handles(Key("t")) and CalendarState().value == date.today()


def test_calendar_with_state_has_clickable_arrows():
    buf = render(Calendar(CalendarState(date(2026, 11, 23)), id="cal"), 28, 8)
    assert buf.lines()[0] == "« ‹    november 2026     › »"
    assert buf.target_at(0, 0) == ("cal", "prev-year") and buf.target_at(27, 0) == ("cal", "next-year")
    assert buf.target_at(2, 0) == ("cal", "prev") and ("cal", 23) in [t for t, _ in buf.regions]
    assert "«" not in render_to_string(Calendar(2026, 11), 28, 8)  # fixed month: no arrows


def test_markdown_table_keeps_pipes_inside_code_and_wraps_when_narrow():
    source = ('| Command | What it does |\n|---|---:|\n| `grep -E "error|fail" log.txt` | **Extended** regex |\n'
              "| `grep -v` | none |\n\nend")
    wide = render_to_string(Markdown(source), 60, 8).split("\n")
    assert wide[0].split("│")[0].strip() == "Command" and "┼" in wide[1]
    assert 'grep -E "error|fail" log.txt' in wide[2] and wide[2].rstrip().endswith("Extended regex")
    assert wide[3].rstrip().endswith("none") and wide[-1] == "end"
    narrow = render_to_string(Markdown(source), 26, 12)
    assert "log.txt" in narrow and all(len(line) <= 26 for line in narrow.split("\n"))
    assert "|---|" not in render_to_string(Markdown("a | b\n---|---\n1 | 2"), 20, 4)


def test_highlight_covers_c_cpp_and_other_common_languages():
    kinds = {text: style.fg for text, style in highlight_line('#include <stdio.h>', "c")}
    assert kinds["#include"] == "$secondary"
    line = dict(highlight_line('    std::cout << "oi" << endl;  // out', "cpp"))
    assert line['"oi"'].fg == "$success" and line["// out"].fg == "$muted" and line["cout"].fg == "$warning"
    assert dict(highlight_line("return 0;", "c++"))["return"].fg == "$secondary"
    assert dict(highlight_line("SELECT name FROM users -- all", "sql"))["SELECT"].bold
    assert dict(highlight_line("public static void main()", "java"))["public"].bold
    assert dict(highlight_line("enabled: true", "yml"))["true"].fg == "$warning"


def test_floating_boxes_do_not_inherit_the_color_of_what_is_under_them():
    under = Text("x" * 400, style="italic $error")
    fg = cell_style("$fg", None, 0)[0]
    buf = render(Layers(under, Modal("plain text", width=24)), 40, 10)
    cells = [buf.styles[i] for i, ch in enumerate(buf.chars) if ch in "plain"]
    assert cells and all(cell[0] == fg and not cell[2] for cell in cells)  # theme foreground, no italic


def test_markdown_copy_flag_gives_code_blocks_a_button_that_needs_no_handler():
    source = "text\n\n```python\nprint('hi')\nx = 1\n```\n"
    assert "⧉" not in render_to_string(Markdown(source), 40, 8)  # off unless asked for
    t = Tester(App(0, Update(), lambda m: Markdown(source, copy=True)), (40, 8))
    target, rect = next((tg, r) for tg, r in t.app._last.regions if isinstance(tg, Copies))
    assert target.text == "print('hi')\nx = 1" and "⧉" in t.screen()
    t.send(Click(rect.x + 1, rect.y))
    assert t.app.copied == "print('hi')\nx = 1" and t.toasts == ["code copied"]
    code = Tester(App(0, Update(), lambda m: Code("a = 1", copy=True)), (30, 2))
    spot = next(r for tg, r in code.app._last.regions if isinstance(tg, Copies))
    assert code.send(Click(spot.x + 1, spot.y)).app.copied == "a = 1"


def test_copy_button_shows_its_tooltip_under_the_pointer():
    t = Tester(App(0, Update(), lambda m: Code("a = 1", copy=True), hover=True), (30, 3))
    spot = next(r for tg, r in t.app._last.regions if isinstance(tg, Copies))
    assert "click to copy" not in t.screen()
    t.send(MouseMove(spot.x + 1, spot.y))
    assert "click to copy" in t.screen().split("\n")[1]  # on the row below the pointer
    t.send(MouseMove(0, 2))
    assert "click to copy" not in t.screen()


def test_hovered_copy_button_lights_up_like_the_other_icons():
    t = Tester(App(0, Update(), lambda m: Code("a = 1", copy=True), hover=True), (30, 3))
    spot = next(r for tg, r in t.app._last.regions if isinstance(tg, Copies))
    i = spot.y * 30 + spot.x + 1
    before = t.app._last.styles[i]
    t.send(MouseMove(spot.x + 1, spot.y))
    lit = t.app._last.styles[i]
    assert lit != before and lit[0] == cell_style("$primary", None, 0)[0] and lit[2] & BOLD
