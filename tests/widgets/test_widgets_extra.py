"""Widgets extras: painéis divididos, menus, escolhas, diálogos de seleção e cronômetros."""

from datetime import date
from pathlib import Path

import pytest

from tela import (
    App,
    Cancelled,
    Changed,
    Click,
    Closed,
    Key,
    MouseMove,
    Picked,
    Release,
    Setting,
    Table,
    Text,
    Update,
    render,
    render_to_string,
    settings,
)
from tela.layout.menu import Menu, MenuItem, MenuState, menu
from tela.layout.panes import SplitPane, SplitState, Tooltip
from tela.testing import Tester
from tela.widgets.choices import (
    ClosableTabs,
    KeyValueEditor,
    KeyValueState,
    MultiSelect,
    MultiSelectState,
    RadioGroup,
    Stepper,
)
from tela.widgets.dialogs import pick_color, pick_date, pick_file
from tela.widgets.timers import Countdown, Gauge, Heatmap, Stopwatch, format_duration


def keys(*names):
    return [Key(n) for n in names]


def run_dialog(cmd, size=(80, 24)):
    got = []
    update = Update()
    update.key("o")(lambda m: (m, cmd))
    update.on((Picked, Cancelled))(lambda m, msg: got.append(msg) or m)
    return Tester(App(0, update, lambda m: Text("fundo")), size=size), got


# ---------------------------------------------------------------- panes


def press_all(state, *keys):
    for name in keys:
        state = state.handle(Key(name))
    return state


def test_split_pane_renders_both_sides_and_divider_target():
    pane = SplitPane(Text("esq"), Text("dir"), ratio=0.5, id="split")
    buf = render(pane, 21, 3)
    lines = buf.lines()
    assert lines[0].startswith("esq") and "│" in lines[0] and lines[0].rstrip().endswith("dir")
    assert buf.target_at(10, 1) == ("split", "divider")


def test_split_pane_vertical_stacks_panes():
    out = render_to_string(SplitPane(Text("cima"), Text("baixo"), ratio=0.5, vertical=True), 10, 5)
    lines = out.split("\n")
    assert lines[0] == "cima" and lines[2] == "─" * 10 and lines[3] == "baixo"


def test_split_pane_rejects_invalid_ratio():
    with pytest.raises(ValueError):
        SplitPane(Text("a"), Text("b"), ratio=1.5)


def test_split_state_keyboard_and_drag():
    s = SplitState(id="split")
    assert s.handle(Key("ctrl+right")).ratio > s.ratio
    assert s.handle(Key("ctrl+up")).ratio == s.ratio  # só ←/→ quando lado a lado
    for _ in range(20):
        s = s.handle(Key("ctrl+left"))
    assert s.ratio == pytest.approx(0.1)  # limite mínimo
    s = SplitState(id="split").handle(Click(10, 1, target=("split", "divider")))
    assert s.dragging
    buf = render(SplitPane(Text("a"), Text("b"), ratio=s.ratio, dragging=s.dragging, id="split"), 21, 3)
    s = s.handle(MouseMove(15, 1, "left", target=buf.target_at(15, 1)))
    assert s.ratio == pytest.approx(0.75)
    assert not s.handle(Click(0, 0, target=None)).dragging


def test_tooltip_floats_only_when_shown():
    assert "dica" not in render_to_string(Tooltip(Text("botão"), "dica", show=False), 20, 3)
    out = render_to_string(Tooltip(Text("botão"), "dica", show=True), 20, 3).split("\n")
    assert out[0] == "botão" and "dica" in out[1]


def test_menu_renders_separator_shortcuts_and_skips_disabled():
    items = ["Abrir", ("Salvar", "ctrl+s"), None, MenuItem("Apagar", disabled=True), "Sair"]
    state = MenuState(items=items)
    buf = render(Menu(state.items, state.index, id="m"), 24, 5)
    lines = buf.lines()
    assert "Salvar" in lines[1] and lines[1].endswith("ctrl+s") and "─" in lines[2]
    assert buf.target_at(2, 1) == ("m", 1) and buf.target_at(2, 3) is None
    state = state.handle(Key("down")).handle(Key("down"))
    assert state.current.label == "Sair"  # pulou o separador e o desabilitado


def test_menu_state_rejects_menu_without_enabled_items():
    with pytest.raises(ValueError):
        MenuState(items=[None, MenuItem("x", disabled=True)])


def test_menu_dialog_picks_and_cancels():
    t, got = run_dialog(menu(["Copiar", "Colar", None, "Sair"], tag="ctx", at=(5, 3)))
    t.press("o")
    assert "Copiar" in t.screen().split("\n")[4]
    t.press("down", "enter")
    t.press("o").click(("menu", 3))
    t.press("o", "esc")
    assert got == [Picked("ctx", "Colar"), Picked("ctx", "Sair"), Cancelled("ctx")]


# ---------------------------------------------------------------- choices


def test_radio_group_marks_selected_and_targets():
    buf = render(RadioGroup(["pix", "cartão"], 1, focused=True, id="pay"), 20, 2)
    assert buf.lines() == ["( ) pix", "(●) cartão"]
    assert buf.target_at(1, 1) == ("pay", 1)


def test_multi_select_state_and_render():
    s = MultiSelectState(count=3)
    s = s.handle(Key(" ")).handle(Key("down")).handle(Key("down")).handle(Key(" "))
    assert s.chosen == frozenset({0, 2}) and s.cursor == 2
    assert s.handle(Key("a")).chosen == frozenset({0, 1, 2})
    assert s.handle(Key("n")).chosen == frozenset()
    assert s.handles(Key(" ")) and not s.handles(Key("x"))
    lines = render_to_string(MultiSelect(["a", "b", "c"], s), 20, 3).split("\n")
    assert lines[0].endswith("[✓] a") and lines[1].endswith("[ ] b") and lines[2].startswith("›")


def test_stepper_shows_done_current_pending():
    out = render_to_string(Stepper(["Conta", "Endereço", "Pagamento"], 1), 60, 1)
    assert out.index("✓ Conta") < out.index("● Endereço") < out.index("○ Pagamento")
    with pytest.raises(ValueError):
        Stepper(["a"], 3)


def test_key_value_state_editing():
    s = KeyValueState()
    assert len(s.rows) == 1 and s.col == 1
    for k in keys("H", "o", "s", "t", "tab", "x", "enter", "A", "tab", "1"):
        s = s.handle(k)
    assert s.pairs() == (("Host", "x"), ("A", "1"))
    s = s.set(col=0).handle(Key(" "))
    assert s.pairs() == (("Host", "x"),)  # desligado não entra
    s = s.handle(Key("ctrl+d"))
    assert len(s.rows) == 1 and s.row == 0
    assert (s.row, s.col) == (0, 0)
    assert (s.handle(Key("tab")).col, s.handle(Key("shift+tab")).col) == (1, 0)


def test_key_value_editor_renders_rows():
    s = KeyValueState().handle(Key("a")).handle(Key("tab")).handle(Key("b"))
    out = render_to_string(KeyValueEditor(s), 30, 3)
    assert "key" in out and "[✓]" in out and "a" in out and "b" in out


def test_closable_tabs_close_target_is_separate():
    buf = render(ClosableTabs(["um", "dois"], 0, id="tabs"), 30, 2)
    line = buf.lines()[0]
    assert "um ×" in line and "dois ×" in line
    close = line.index("×")
    assert buf.target_at(close, 0) == ("tabs", "close", 0)
    assert buf.target_at(1, 0) == ("tabs", 0)


# ---------------------------------------------------------------- pick dialogs


def test_pick_file_navigates_filters_and_picks(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guia.md").write_text("x")
    (tmp_path / "leia.txt").write_text("x")
    (tmp_path / ".oculto").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, tag="arq"))
    t.press("o")
    screen = t.screen()
    assert "docs" in screen and "leia.txt" in screen and ".oculto" not in screen
    t.press("enter")  # abre docs (primeiro item)
    assert "guia.md" in t.screen()
    t.press("down", "enter")
    assert got[-1] == Picked("arq", tmp_path / "docs" / "guia.md")
    t.press("o").type("leia").press("enter")
    assert got[-1] == Picked("arq", tmp_path / "leia.txt")
    t.press("o", "esc")
    assert got[-1] == Cancelled("arq")


def test_pick_file_only_dirs_and_unreadable(tmp_path: Path):
    (tmp_path / "a").mkdir()
    (tmp_path / "f.txt").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, tag="dir", only_dirs=True))
    t.press("o")
    assert "f.txt" not in t.screen()
    t.press("enter")
    assert got[-1] == Picked("dir", tmp_path / "a")
    with pytest.raises(ValueError):
        pick_file(tmp_path / "f.txt", tag="x")
    t, _ = run_dialog(pick_file(tmp_path / "a", tag="x"))
    t.press("o")
    assert "empty folder" in t.screen()


def test_pick_date_moves_and_picks():
    t, got = run_dialog(pick_date(date(2024, 1, 31), tag="dia"))
    t.press("o")
    assert "january 2024" in t.screen()
    t.press("pgdn", "enter")  # fevereiro não tem 31: vai para 29
    t.press("o", "right", "down", "enter")
    t.press("o", "left", "up", "pgup", "enter")
    assert got == [Picked("dia", date(2024, 2, 29)), Picked("dia", date(2024, 2, 8)),
                   Picked("dia", date(2023, 12, 23))]


def test_pick_color_grid_and_preview():
    with pytest.raises(ValueError):
        pick_color("azul", tag="cor")
    t, got = run_dialog(pick_color("#7aa2f7", tag="cor"))
    t.press("o")
    assert "#7aa2f7" in t.screen()
    t.press("enter")
    t.press("o", "right", "enter")
    assert got[0].value.startswith("#") and len(got[0].value) == 7
    assert got[1].value != got[0].value


# ---------------------------------------------------------------- timers


def test_format_duration():
    assert format_duration(0) == "00:00"
    assert format_duration(65.9) == "01:05"
    assert format_duration(3723) == "1:02:03"
    with pytest.raises(ValueError):
        format_duration(-1)


def test_stopwatch_is_deterministic():
    s = Stopwatch()
    assert s.tick(5).elapsed == 0  # parado não conta
    s = s.start().tick(1.5).tick(1)
    assert s.elapsed == 2.5 and s.running
    s = s.pause().tick(10)
    assert s.elapsed == 2.5 and s.reset().elapsed == 0
    with pytest.raises(ValueError):
        s.tick(-1)


def test_countdown_stops_at_zero():
    c = Countdown(10).start().tick(4)
    assert c.remaining == 6 and c.ratio == pytest.approx(0.4)
    c = c.tick(100)
    assert c.remaining == 0 and c.done and not c.running
    assert c.reset().remaining == 10
    with pytest.raises(ValueError):
        Countdown(0)


def test_gauge_draws_braille_arc_and_label():
    out = render_to_string(Gauge(0.5, label="cpu"), 20, 6)
    assert any("⠀" < ch <= "⣿" for ch in out)
    assert "cpu 50%" in out
    with pytest.raises(ValueError):
        Gauge(2)


def test_heatmap_grid_and_days():
    out = render_to_string(Heatmap([[0, 1, 2], [3, 4, 5]]), 10, 2).split("\n")
    assert out[0].count("■") == 3 and out[1].count("■") == 3
    days = {date(2024, 1, 1): 3, date(2024, 1, 10): 1}  # segunda-feira e quarta da semana seguinte
    out = render_to_string(Heatmap(days), 20, 7).split("\n")
    assert len(out) == 7 and out[0].count("■") == 2


BAR = [("Arquivo", ["Abrir", ("Salvar", "ctrl+s"), ("Exportar", ["PNG", "SVG"])]), ("Ajuda", ["Sobre"])]


def test_menu_bar_opens_submenus_with_keys_and_picks_the_leaf():
    bar = MenuState(items=BAR, horizontal=True, id="bar")
    assert bar.picked(Key("enter")) is None  # "Arquivo" tem submenu: enter abre, não escolhe
    bar = press_all(bar, "enter", "down", "down", "right")
    assert bar.leaf.current.label == "PNG"
    screen = render_to_string(Menu(bar), 50, 8)
    assert "Arquivo" in screen and "Exportar" in screen and "SVG" in screen
    assert bar.picked(Key("enter")).label == "PNG"
    bar = press_all(bar, "left")  # fecha só o submenu de dentro
    assert bar.leaf.current.label == "Exportar" and bar.sub is not None
    bar = press_all(bar, "right")
    assert bar.current.label == "Arquivo" and bar.leaf.current.label == "PNG"
    bar = press_all(bar, "right")  # PNG não tem submenu: a tecla volta para a barra, que troca de menu
    assert bar.current.label == "Ajuda" and bar.leaf.current.label == "Sobre"
    assert press_all(bar, "esc").sub is None and not press_all(bar, "esc").handles(Key("esc"))


def test_menu_bar_click_and_hover_follow_targets():
    bar = MenuState(items=BAR, horizontal=True, id="bar")
    assert not bar.handles(Click(0, 0, target=("outro", 0))) and not bar.handles(Click(0, 0, target=None))
    assert bar.handle(MouseMove(0, 0, target=("bar", 1))).index == 0  # barra fechada não abre com o mouse
    bar = bar.handle(Click(0, 0, target=("bar", 0)))
    buf = render(Menu(bar), 50, 8)
    assert {("bar", 0), ("bar", 1), ("bar", 0, 0), ("bar", 0, 2)} <= {t for t, _ in buf.regions}
    bar = bar.handle(MouseMove(0, 0, target=("bar", 0, 2)))
    assert bar.leaf.current.label == "PNG"
    assert bar.picked(Click(0, 0, target=("bar", 0, 2))) is None  # item com submenu não é escolha
    assert bar.picked(Click(0, 0, target=("bar", 0, 2, 1))).label == "SVG"
    assert bar.handle(Click(0, 0, target=("bar", 0))).sub is None  # clicar de novo fecha


def test_context_menu_dialog_walks_into_submenu():
    t, got = run_dialog(menu(["Copiar", ("Mais", ["Renomear", "Apagar"])], tag="ctx", at=(2, 1)))
    t.press("o", "down", "enter", "down")
    assert "Apagar" in t.screen()
    t.press("esc")  # fecha o submenu, o menu continua
    assert t.dialog is not None
    t.press("right", "down", "enter")
    assert got == [Picked("ctx", "Apagar")]


def test_table_from_records_aligns_numbers_and_from_csv_reads_header(tmp_path):
    table = Table.from_records([{"nome": "ana", "idade": 31}, {"nome": "beatriz", "idade": 7}])
    assert table.align == ["left", "right"]
    lines = render_to_string(table, 20, 4).split("\n")
    assert lines[2].rstrip() == "ana         31" and lines[3].rstrip() == "beatriz      7"
    file = tmp_path / "dados.csv"
    file.write_text("cidade;uf\nRecife;PE\n\nNatal;RN\n", encoding="utf-8")
    from_file = Table.from_csv(file, delimiter=";", align=("center", "left"))
    assert list(from_file.columns) == ["cidade", "uf"] and from_file.rows == (("Recife", "PE"), ("Natal", "RN"))
    assert Table.from_csv("a,b\n1,2").rows == (("1", "2"),)
    with pytest.raises(ValueError, match="vazio"):
        Table.from_csv("")
    with pytest.raises(ValueError, match="align"):
        Table(["a", "b"], [], align=["meio", "left"])
    with pytest.raises(TypeError, match="dict"):
        Table.from_records([("a", 1)])


def test_pick_file_save_names_the_file_and_confirms_overwrite(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "leia.txt").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, tag="salvar", save=True, name="novo.txt"))
    t.press("o")
    assert "Save file" in t.screen() and "novo.txt" in t.screen()
    t.press("enter")
    assert got[-1] == Picked("salvar", tmp_path / "novo.txt") and not (tmp_path / "novo.txt").exists()
    t.press("o", "right", "enter")  # → abre docs: o destino passa a ser ela
    assert got[-1] == Picked("salvar", tmp_path / "docs" / "novo.txt")
    t.press("o").click(("file-item", 1))  # clicar num arquivo copia o nome dele
    t.press("enter")
    assert "already exists" in t.screen() and len(got) == 2
    t.press("esc")
    assert t.dialog is not None and "already exists" not in t.screen()
    t.press("enter", "enter")
    assert got[-1] == Picked("salvar", tmp_path / "leia.txt")
    t.press("o", *["backspace"] * len("novo.txt"), "enter")  # sem nome não salva
    assert t.dialog is not None and len(got) == 3
    t.type("a/b").press("enter")
    assert t.dialog is not None
    with pytest.raises(ValueError, match="não combinam"):
        pick_file(tmp_path, save=True, only_dirs=True)


def test_settings_dialog_changes_live_and_closes():
    items = [Setting("md", "Markdown", True, help="formata"), Setting("modo", "Modo", "auto", options=("ler", "auto"))]
    t, _ = run_dialog(settings(items, tag="cfg"))
    got = []
    t.app.update.on((Changed, Closed))(lambda m, msg: got.append(msg) or m)
    t.press("o", " ")
    assert "formata" in t.screen() and got == [Changed("cfg", "md", False)]
    t.press("left")  # já desligado: nada muda, nada é enviado
    t.press("down", "right", "right")
    assert got[1:] == [Changed("cfg", "modo", "ler"), Changed("cfg", "modo", "auto")]
    t.click(("setting", 0)).press("esc")
    assert got[-2:] == [Changed("cfg", "md", True), Closed("cfg")] and t.dialog is None
    with pytest.raises(ValueError, match="não está em"):
        Setting("x", "X", "z", options=("a", "b"))
    with pytest.raises(ValueError, match="True ou False"):
        Setting("x", "X", "sim")


def test_choice_states_ignore_mouse_messages_instead_of_crashing():
    assert not MultiSelectState(count=2).handles(Release(0, 0))
    assert not KeyValueState().handles(Release(0, 0))
