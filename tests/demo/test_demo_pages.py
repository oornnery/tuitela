"""As páginas novas do demo: uma interação de verdade (teclado ou mouse) em cada uma."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from tela import App, Key, Loaded, MouseMove, Paste, Rect, Release, Resource, demo
from tela.demo.pages import async_data, timers
from tela.testing import Tester

SIZE = (112, 36)


def open_page(name: str) -> Tester:
    t = Tester(App(demo.Demo(), demo.update, demo.view, subscriptions=demo.subscriptions), SIZE)
    t.app.model = demo.Demo().go(next(i for i, p in enumerate(demo.PAGES) if p.name == name), "page")
    return t.send(demo.app.Tick())


def region(t: Tester, target) -> Rect:
    return next(r for found, r in t.app._last.regions if found == target)


def drag(t: Tester, source, target) -> Tester:
    """Aperta em `source`, arrasta até `target` e solta lá."""
    t.click(source)
    end = region(t, target)
    return t.send(MouseMove(end.x, end.y, "left")).send(Release(end.x, end.y))


def test_panes_divider_drags_tooltip_shows_and_menu_picks():
    t = open_page("Painéis")
    before = t.model.state.split.ratio
    divider = region(t, ("split", "divider"))
    t.click(("split", "divider")).send(MouseMove(divider.x + 20, divider.y, "left"))
    t.send(Release(divider.x + 20, divider.y))
    assert t.model.state.split.ratio > before and not t.model.state.split.dragging
    button = region(t, "contexto")
    t.send(MouseMove(button.x, button.y))
    assert "abre o menu de contexto" in t.screen()
    t.press("m", "enter")
    assert t.model.state.picked == "Abrir"


def test_choices_stepper_advances_and_multiselect_toggles():
    t = open_page("Escolhas")
    t.click("avancar")
    assert t.model.state.step == 1
    t.press("right", "left", "left")
    assert t.model.state.step == 0
    t.click(("lingua", 2))
    assert t.model.state.langs.chosen == {0, 2}


def test_choices_tab_walks_key_value_cells_then_leaves():
    t = open_page("Escolhas")
    t.press("tab", "tab", "tab").type("Accept")
    assert t.model.state.focus.current == "kv" and t.model.state.kv.pairs() == (("Accept", ""),)
    t.press("tab", "tab")
    assert t.model.state.focus.current == "abas"


def test_pickers_date_answer_shows_up():
    t = open_page("Seletores")
    t.press("d")
    assert t.dialog is not None
    t.press("enter")
    assert t.model.state.day == f"{date.today():%d/%m/%Y}" and t.model.state.day in t.screen()


def test_editing_find_selects_and_copy_sends_to_clipboard():
    t = open_page("Edição")
    t.press("tab", "enter")
    assert t.model.state.text.selected_text == "estudar"
    t.press("alt+c")
    assert t.app.copied == "estudar" and "copiados" in t.toasts[-1]
    t.press("tab", "ctrl+a", "backspace", "ctrl+z")
    assert t.model.state.text.value.startswith("Segunda")


def test_dragdrop_moves_card_between_lists_and_lists_dropped_files():
    t = open_page("Arrastar")
    drag(t, ("afazer", 0), ("feito", 0))
    assert t.model.state.feito[0] == "lavar a louça" and "lavar a louça" not in t.model.state.afazer
    drag(t, ("dias", 0), ("dias", 2))
    assert t.model.state.tabs[2] == "segunda"
    t.send(Paste(str(Path(__file__))))
    assert Path(__file__).name in t.screen()


def test_timers_pulse_moves_the_clocks_only_while_running():
    t = open_page("Tempo")
    assert timers.subscriptions(t.model.state) == []
    t.press(" ", "c")
    for _ in range(10):
        t.send(timers.Pulse())
    assert round(t.model.state.watch.elapsed, 6) == 1.0 and t.model.state.timer.remaining < timers.COUNTDOWN
    assert "rodando" in t.screen() and timers.subscriptions(t.model.state)


def test_graphics_qr_follows_the_typed_text():
    t = open_page("Gráficos")
    t.click(("secao", 2))
    before = t.screen()
    t.type("x")
    assert t.model.state.text.value == "https://example.comx" and t.screen() != before


def test_async_data_failure_shows_error_and_retry_recovers(monkeypatch):
    monkeypatch.setattr(async_data, "DELAY", 0)
    t = open_page("Dados assíncronos")
    assert t.model.state.data.is_loading
    t.send(Loaded("linguas", Resource.ready(async_data.LANGS)))
    t.press("f")
    _, cmd = async_data.update(t.model.state, Key("r"))
    t.press("r").send(cmd())
    assert "falhou" in t.screen() and t.model.state.data.error
    _, cmd = async_data.update(t.model.state, Key("r"))
    t.press("r").send(cmd())
    assert t.model.state.data.value == async_data.LANGS and "Haskell" in t.screen()


def test_diagrams_redraw_while_typing_and_click_marks_a_node():
    t = open_page("Diagramas")
    assert "Decisão" in t.screen()
    t.click(("desenho", "B"))
    assert t.model.state.selected == "B"
    t.press("f2")
    assert "Banco" in t.screen() and t.model.state.selected is None
    t.press("enter").type("x y")
    assert "linha 7" in t.screen()  # texto inválido vira mensagem de erro, sem exceção


def test_menu_bar_opens_submenu_and_picks_by_key_and_click():
    t = open_page("Painéis")
    t.press("b", "down", "down", "right")
    assert "PNG" in t.screen() and "Salvar" in t.screen()
    t.press("down", "enter")
    assert t.model.state.picked == "SVG" and t.model.state.bar.sub is None
    t.click(("barra", 2)).click(("barra", 2, 1))
    assert t.model.state.picked == "Sobre"
    t.click(("barra", 0)).press("esc")
    assert t.model.state.bar.sub is None and t.model.focus == "page"


def test_pickers_save_dialog_answers_with_the_new_path():
    t = open_page("Seletores")
    t.press("s")
    assert "Save file" in t.screen() and "notas.txt" in t.screen()
    t.press("enter")
    assert "notas.txt" in t.model.state.saved
