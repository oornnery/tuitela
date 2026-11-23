from pathlib import Path

import pytest

from tela import (
    App,
    BarChart,
    Box,
    Checkbox,
    Click,
    Code,
    Field,
    Grid,
    Help,
    Input,
    Key,
    ListView,
    Markdown,
    Modal,
    Model,
    Panel,
    Progress,
    Rule,
    Scroll,
    Select,
    SetTheme,
    Sparkline,
    Style,
    Switch,
    Table,
    Tabs,
    Text,
    TextArea,
    Toast,
    Toasts,
    Tree,
    TreeNode,
    Update,
    Viewport,
    clamp,
    col,
    flatten_tree,
    highlight_line,
    layers,
    markup,
    move,
    quit,
    remove_at,
    render,
    render_to_string,
    row,
    set_at,
    set_theme,
)
from tela.core.keys import KeyParser, MouseMove
from tela.render.style import BOLD, STRIKE
from tela.testing import assert_snapshot, press

SNAPSHOTS = Path(__file__).parent / "snapshots"


@pytest.fixture(autouse=True)
def default_theme():
    set_theme("tokyo-night")
    yield
    set_theme("tokyo-night")


# ---------------------------------------------------------------- estilo e tema


def test_style_kwargs_parse_and_merge():
    assert Style.parse("bold $primary on $surface") == Style(fg="$primary", bg="$surface", bold=True)
    assert Style.parse("b i not bold") == Style(bold=False, italic=True)
    merged = Style(fg="red", bold=True) | "blue strike"
    assert merged == Style(fg="blue", bold=True, strike=True)
    assert merged.flags == BOLD | STRIKE
    assert Style(bold=True) | None == Style(bold=True)


def test_invalid_styles_fail_fast():
    with pytest.raises(ValueError, match="token"):
        Style(fg="$nope")
    with pytest.raises(ValueError, match="cor inválida"):
        Style(fg="#12")
    with pytest.raises(ValueError, match="depois de 'on'"):
        Style.parse("bold on")


def test_theme_tokens_resolve_and_switch():
    set_theme("nord")
    assert render(Text("x", style="$primary"), 1, 1).styles[0][0] == "38;2;136;192;208"
    set_theme("gruvbox")
    assert render(Text("x", style="$primary"), 1, 1).styles[0][0] == "38;2;131;165;152"
    with pytest.raises(ValueError, match="tema desconhecido"):
        set_theme("nope")


# ---------------------------------------------------------------- texto


def test_text_spans_and_markup():
    t = markup("[bold $primary]tela[/] · [i]oi[/]")
    assert t.plain == "tela · oi"
    assert [st for _, st in t.spans] == [Style(fg="$primary", bold=True), Style(), Style(italic=True)]
    assert markup(r"\[x] feito").plain == "[x] feito"
    with pytest.raises(ValueError, match="sem tag aberta"):
        markup("oi[/]")


def test_text_spans_wrap_keep_styles():
    buf = render(Text(("aaa ", "bold"), "bbb"), 4, 2)
    assert buf.lines() == ["aaa", "bbb"]
    assert buf.styles[0][2] == BOLD and buf.styles[4][2] == 0


def test_text_no_wrap_ellipsis():
    assert render_to_string(Text(("abc", "bold"), "defgh", wrap=False), 5, 1) == "abcd…"


# ---------------------------------------------------------------- layout


def test_panel_title_and_focus():
    assert render_to_string(Panel("oi", title="T"), 10, 3) == "╭─ T ────╮\n│ oi     │\n╰────────╯"


def test_grid_and_rule():
    assert render_to_string(Grid("a", "b", "c", columns=2, gap=0), 4, 2) == "a b\nc"
    assert render_to_string(Rule("x"), 8, 1) == "── x ───"


def test_viewport_scrolls_and_clamps():
    content = col(*[str(i) for i in range(10)])
    assert render_to_string(Viewport(content, 3, scrollbar=False), 3, 2) == "3\n4"
    assert render_to_string(Viewport(content, 99, scrollbar=False), 3, 2) == "8\n9"


def test_layers_modal_draws_on_top_and_dims():
    buf = render(layers(Text("x" * 40), Modal("oi", width=10)), 20, 7)
    assert "oi" in "\n".join(buf.lines())
    assert buf.styles[0][2] & 2  # fundo escurecido


# ---------------------------------------------------------------- componentes


def test_widgets_snapshot():
    tree = (TreeNode("src", (TreeNode("a.py"), TreeNode("b.py"))), TreeNode("README"))
    ui = col(
        Tabs(["Um", "Dois"], 1),
        row(Checkbox("ok", True), Text("  "), Switch(False, "wifi")),
        Select(["a", "b"], 1, width=8),
        Progress(0.5, label=True, width=20),
        Sparkline([1, 2, 3, 4, 5, 6, 7, 8]),
        BarChart([("x", 2), ("yy", 4)], width=20),
        Tree(tree, 1, {"src"}),
        Table(["a", "b"], [["1", "2"]], sorted_by=(0, True)),
        Help([("q", "sai")]),
        Markdown("# T\n\n- **a**\n- `b`"),
    )
    assert_snapshot(ui, 30, 30, SNAPSHOTS / "widgets.txt")


def test_listview_render_callback_and_click_targets():
    buf = render(ListView(["a", "b"], 1, render=lambda s: Text(s.upper()), id="l"), 6, 2)
    assert buf.lines() == ["  A", "› B"]
    assert buf.target_at(3, 1) == ("l", 1)


def test_input_textarea_toasts():
    assert render_to_string(Input("", placeholder="nome"), 8, 1) == "nome"
    assert render_to_string(Input("abc", password=True), 8, 1) == "•••"
    assert render_to_string(TextArea("a\nb", line_numbers=True), 6, 2) == "1 a\n2 b"
    assert "salvo" in render_to_string(Toasts([Toast("salvo", "success")]), 20, 3)


def test_flatten_tree():
    tree = (TreeNode("a", (TreeNode("b"), TreeNode("c"))),)
    assert [r.node.label for r in flatten_tree(tree)] == ["a"]
    rows = flatten_tree(tree, {"a"})
    assert [(r.node.label, r.prefix) for r in rows] == [("a", ""), ("b", "├─ "), ("c", "└─ ")]


# ---------------------------------------------------------------- entrada


def test_mouse_parser():
    events = KeyParser().feed(b"\x1b[<0;5;3M\x1b[<65;1;1M\x1b[<64;1;1M\x1b[<32;2;2M")
    assert events == [Click(4, 2), Scroll(0, 0, 1), Scroll(0, 0, -1), MouseMove(1, 1, "left")]


def test_edit_area():
    v = "ab\ncde"

    def at(cursor: int, name: str) -> tuple[str, int]:
        f = Field(v, cursor, multiline=True).handle(Key(name))
        return f.value, f.cursor

    assert at(5, "up") == (v, 2)  # cursor em "e"
    assert at(1, "down") == (v, 4)
    assert at(1, "enter") == ("a\nb\ncde", 2)
    assert at(4, "home") == (v, 3)


def test_update_keys_bind_and_help():
    keys = Update()
    keys.key("+", "up", help="soma")(lambda m: m + 1)
    keys.key("x", "space")(lambda m, k: m * 10)
    assert keys(1, Key("+")) == 2 and keys(1, Key("up")) == 2
    assert keys(2, Key("x")) == 20 and keys(2, Key(" ")) == 20
    assert keys(2, Key("z")) == 2
    assert keys(2, "não é tecla") == 2
    assert render_to_string(keys.help(), 20, 1) == "+/↑ soma"
    assert render_to_string(Help(keys), 20, 1) == "+/↑ soma"
    with pytest.raises(ValueError, match="já tem atalho"):
        keys.key("+")(lambda m: m)


# ---------------------------------------------------------------- estado


class Counter(Model):
    n: int = 0
    items: tuple[int, ...] = ()


def test_model_and_helpers():
    m = Counter().set(n=2)
    assert m == Counter(2)
    with pytest.raises(AttributeError):
        m.n = 3  # type: ignore[misc]
    t = (1, 2, 3)
    assert set_at(t, 1, 9) == (1, 9, 3) and remove_at(t, 0) == (2, 3)
    assert move(t, 0, 5) == ((2, 3, 1), 2)
    assert clamp(5, 0, -1) == 0


def test_press_and_quit():
    keys = Update()
    keys.key("+")(lambda m: m.set(n=m.n + 1))
    keys.key("q")(quit)
    assert press(keys, Counter(), "+", "+", "q", "+").n == 2


# ---------------------------------------------------------------- app


def test_app_frame_click_target_and_theme():
    def view(m):
        return col(Text("topo"), Box("botão", id="ok"))

    seen = []
    app = App(Counter(), lambda m, msg: seen.append(msg) or m, view)
    app._last = app.frame((10, 2))
    app._apply(Click(1, 1))
    app._apply(SetTheme("nord"))
    assert seen[0].target == "ok"
    assert app.theme.name == "nord"


def _demo(page: str | None = None):
    from tela import demo
    from tela.testing import Tester

    t = Tester(App(demo.Demo(), demo.update, demo.view, subscriptions=demo.subscriptions), (112, 36))
    if page:
        t.app.model = demo.Demo().go(next(i for i, p in enumerate(demo.PAGES) if p.name == page), "page")
        t.send(demo.app.Tick())
    return demo, t


def test_demo_renders_every_page_with_its_code():
    demo, t = _demo()
    assert len({p.name for p in demo.PAGES}) == len(demo.PAGES)
    for i, page in enumerate(demo.PAGES):
        t.app.model = demo.Demo().go(i, "page")
        t.send(demo.app.Tick())
        assert page.name in t.screen() and "código" in t.screen() and page.group.upper() in t.screen()


def test_demo_navigation_search_and_palette():
    demo, t = _demo()
    t.press("down", "down", "enter")
    assert t.model.page.name == "Componentes" and t.model.focus == "page"
    t.press("esc")
    assert t.model.focus == "nav"
    t.press("ctrl+p").type("listas").press("enter")
    assert t.model.page.name == "Listas"
    t.press("/").type("roxa")
    assert t.model.searching and "ListView (2)" in t.screen()  # Uva e Amora
    t.press("enter", "down")
    assert not t.model.searching and t.model.state.fruit.index == 1
    tabela = next(i for i, p in enumerate(demo.PAGES) if p.name == "Tabela")
    t.click(("nav", tabela))  # o menu rola com a seleção; clica num item que está visível
    assert t.model.page.name == "Tabela" and t.model.query.value == ""


def test_demo_pages_keep_their_own_state():
    _, t = _demo("Tabela")
    t.press("s", "down")
    assert t.model.state.sort == (1, False) and t.model.state.row.index == 1
    t.press("esc", "down", "up")  # sai e volta: o estado da página continua lá
    assert t.model.page.name == "Tabela" and t.model.state.sort == (1, False)


def test_demo_form_types_q_and_saves_with_toast():
    _, t = _demo("Formulário")
    t.type("Ana q")
    assert t.model.state.name.value == "Ana q"  # q no campo é texto, não sai
    t.click("termos")
    t.click("salvar")
    assert t.toasts[-1].startswith("Ana q salvo")


def test_demo_dialogs_theme_and_quit():
    _, t = _demo("Janelas")
    t.press("p").type("Bia").press("enter")
    assert "Prompted(tag='p', value='Bia')" in t.model.state.reply
    t.press("o", "2")
    assert "Picked(tag='o', value='Descartar')" in t.model.state.reply
    t.press("t", "down")
    assert t.app.theme.name == "catppuccin-mocha"  # prévia
    t.press("esc")
    assert t.app.theme.name == "tokyo-night"
    t.press("q")
    assert "Sair da galeria?" in t.screen()
    t.press("left", "enter")
    assert not t.running


def test_demo_subscriptions_and_animation_follow_the_page():
    from tela import Every

    demo, t = _demo("Log ao vivo")
    assert len(demo.subscriptions(t.model)) == 2
    t.press(" ")
    assert demo.subscriptions(t.model) == [Every(0.08, demo.app.Tick())]  # pausado: só o relógio
    _, t = _demo("Animações")
    t.send(demo.app.Tick()).send(demo.app.Tick())
    assert t.model.state.frame == 3  # só a página aberta anima


def test_demo_fields_validation_and_tabs():
    _, t = _demo("Campos")
    t.type("oi").press("tab").type("x").press("tab", "tab", "tab").type("q")
    assert t.model.state.fields[0].value == "oi" and t.model.state.fields[1].value == "segredox"
    assert t.model.state.fields[4].value.startswith("q")  # no editor, q é texto
    _, t = _demo("Validação")
    t.press("tab").type("12a345678999")
    assert t.model.state.fields[1].value == "12345678"  # só números, até 8
    _, t = _demo("Abas")
    t.press("right")
    t.click(("tabs", 2))
    assert t.model.state.tab == 2 and "Notas" in t.screen()


def test_custom_component_builds_once_per_instance():
    from tela import Component

    calls = []

    class Card(Component):
        def build(self):
            calls.append(1)
            return Text("cartão")

    assert render_to_string(Card(), 10, 1) == "cartão" and len(calls) == 1
    with pytest.raises(NotImplementedError):
        Component().build()


def test_highlight_line_python_and_unknown_language():
    from tela.render.syntax import STYLES

    spans = dict(highlight_line('def ola(n=1): return "oi"  # c', "python"))
    assert spans["def"] == STYLES["keyword"] and spans["ola"] == STYLES["func"]
    assert spans["1"] == STYLES["number"] and spans['"oi"'] == STYLES["string"]
    assert spans["# c"] == STYLES["comment"]
    assert dict(highlight_line("let x = true; // ok", "rs"))["// ok"] == STYLES["comment"]
    assert highlight_line("qualquer coisa", "cobol") == (("qualquer coisa", Style()),)


def test_code_block_and_textarea_with_language():
    assert render_to_string(Code("a = 1\nb = 2", highlight_lines={2}), 12, 2) == "1  a = 1\n2▌ b = 2"
    buf = render(TextArea("x = 1", 0, language="python", line_numbers=True, focused=False), 10, 1)
    assert buf.lines() == ["1 x = 1"]
    assert buf.styles[6][0] is not None  # o 1 está colorido
    md = render_to_string(Markdown("```python\nx = 1\n```"), 12, 1)
    assert md == " x = 1"


# ---------------------------------------------------------------- API nova: Update, efeitos, Tester


def _counter_app():
    from tela import Cancelled, Confirmed, Update, confirm, toast
    from tela.testing import Tester

    class C(Model):
        n: int = 0
        log: tuple[str, ...] = ()

    update = Update()

    @update.key("+", help="soma")
    def inc(m):
        return m.set(n=m.n + 1), toast(f"agora {m.n + 1}")

    @update.key("q", help="sai")
    def ask_quit(m):
        return m, confirm("Sair mesmo?", tag="sair", yes="Sair")

    @update.on(Confirmed, tag="sair")
    def bye(m):
        quit()

    @update.on(Cancelled)
    def cancelled(m, msg):
        return m.set(log=m.log + (f"cancelou {msg.tag}",))

    @update.on(Click, target=("item", int))
    def clicked(m, msg):
        return m.set(n=msg.target[1])

    def view(m):
        return col(Text(f"n={m.n}"), ListView(["a", "b", "c"], 0, id="item"), update.help())

    return Tester(App(C(), update, view), size=(60, 20)), update


def test_update_decorators_keys_attrs_and_help():
    t, _ = _counter_app()
    t.press("+", "+")
    assert t.model.n == 2 and t.toasts == ["agora 1", "agora 2"]
    assert "+ soma · q sai" in t.screen()
    t.click(("item", 2))
    assert t.model.n == 2
    t.send(Click(0, 2, target=None))  # clique fora de qualquer alvo: nada acontece


def test_confirm_dialog_flow_through_the_app():
    t, _ = _counter_app()
    t.press("q")
    assert t.dialog is not None and "Sair mesmo?" in t.screen()
    t.press("esc")
    assert t.dialog is None and t.model.log == ("cancelou sair",)
    t.press("q", "left", "enter")  # marca Sair e confirma
    assert not t.running


def test_palette_prompt_and_theme_dialogs():
    from tela import Picked, Prompted, Update, palette, pick_theme, prompt
    from tela.testing import Tester

    got = []
    update = Update()
    update.key("p")(lambda m: (m, palette(["abrir arquivo", ("salvar", "ctrl+s"), "sair"], tag="cmd")))
    update.key("n")(lambda m: (m, prompt("Nome:", tag="nome")))
    update.key("t")(lambda m: (m, pick_theme()))
    update.on((Picked, Prompted))(lambda m, msg: got.append(msg) or m)
    t = Tester(App(0, update, lambda m: Text("x")), size=(80, 24))

    t.press("p").type("slv").press("enter")
    assert got[-1] == Picked("cmd", "salvar")
    t.press("n").type("Ana").press("enter")
    assert got[-1] == Prompted("nome", "Ana")
    t.press("t", "down", "down")
    assert t.app.theme.name == "gruvbox"  # prévia ao navegar
    t.press("esc")
    assert t.app.theme.name == "tokyo-night"
    t.press("t", "down", "enter")
    assert got[-1] == Picked("theme", "catppuccin-mocha") and t.app.theme.name == "catppuccin-mocha"


def test_update_when_and_include_and_fallback():
    inner = Update()
    outer = Update()
    outer.key("x", when=lambda m: m > 0)(lambda m: m * 10)
    outer.include(inner)
    inner.key("y")(lambda m: m + 1)
    outer.fallback(lambda m, msg: -1)
    assert outer(1, Key("x")) == 10 and outer(0, Key("x")) == -1
    assert outer(1, Key("y")) == 2


def test_subscriptions_and_field_selection():
    from tela import Every, Field, Selection, every

    assert every(0.5, "t") == Every(0.5, "t")
    with pytest.raises(ValueError):
        every(0, "t")
    f = Field("ab").handle(Key("left")).handle(Key("x"))
    assert (f.value, f.cursor) == ("axb", 2)
    assert Field("a\nb", multiline=True).handle(Key("enter")).value == "a\nb\n"
    s = Selection(count=5).handle(Key("pgdn"))
    assert s.index == 4 and s.handle(Key("home")).index == 0 and Selection(count=3, wrap=True).move(-1).index == 2


def test_layout_align_percent_minmax_and_collapsible():
    from tela import Collapsible

    assert render_to_string(row(Text("a", width="50%"), Text("b")), 10, 1) == "a    b"
    assert render_to_string(col(Text("fim"), align="end"), 6, 1) == "   fim"
    assert render_to_string(row(Text("x" * 9, grow=1, max_width=3), Text("|")), 10, 1) == "xxx|"
    closed = Collapsible("T", Text("corpo"), summary="1 linha", id="c")
    assert render_to_string(closed, 20, 2) == "▸ T  1 linha"
    buf = render(Collapsible("T", Text("corpo"), open=True, id="c"), 20, 2)
    assert buf.lines() == ["▾ T", "  corpo"] and buf.target_at(0, 0) == "c"


def test_svg_export_and_colored_snapshot(tmp_path):
    from tela.render.export import to_svg

    svg = to_svg(render(Text("oi", style="bold $primary"), 4, 1))
    assert svg.startswith("<svg") and ">oi<" in svg and 'font-weight="bold"' in svg
    assert_snapshot(Text("x", style="$error"), 2, 1, tmp_path / "c.txt", colors=True)
    assert "\x1b[" in (tmp_path / "c.txt").read_text()


# ---------------------------------------------------------------- rodada 3: componentes, animação, widgets


def test_field_limits_input_prefix_and_formfield():
    from tela import Field, FormField

    f = Field(max_length=3, allowed=r"[0-9]")
    for k in "1a234":
        f = f.handle(Key(k))
    assert f.value == "123"
    assert render_to_string(Input("10", prefix="R$ ", suffix=" ,00"), 16, 1) == "R$ 10        ,00"
    out = render_to_string(FormField("CEP", Input("123"), error="curto", counter=(3, 8), required=True), 20, 5)
    assert out.splitlines()[0] == "CEP *            3/8" and "✗ curto" in out


def test_header_footer_and_theme_key():
    from tela import Footer, Header, Update
    from tela.testing import Tester

    assert render_to_string(Header("app", "sub", right="dir"), 20, 1) == "app · sub        dir"
    update = Update()
    update.key("q", help="sai")(quit)
    assert render_to_string(Footer(update, "info"), 20, 1) == "q sai           info"
    t = Tester(App(0, update, lambda m: Text("x"), theme_key="ctrl+t"), (80, 20))
    t.press("ctrl+t", "down", "enter")
    assert t.app.theme.name == "catppuccin-mocha" and t.dialog is None


def test_choose_dialog():
    from tela import Picked, Update, choose
    from tela.testing import Tester

    got = []
    update = Update()
    update.key("c")(lambda m: (m, choose("Rodar?", ["Sim", "Sempre", "Não"], tag="perm", body=["ls"])))
    update.on(Picked)(lambda m, msg: got.append(msg.value) or m)
    t = Tester(App(0, update, lambda m: Text("x")), (90, 20))
    t.press("c")
    assert "Rodar?" in t.screen() and "1. Sim" in t.screen() and "3. Não" in t.screen()
    t.press("right", "enter")
    t.press("c", "3")
    t.press("c").click(("dialog-option", 0))
    assert got == ["Sempre", "Não", "Sim"]


def test_tween_easing_blend_gradient_pulse():
    from tela import Tween, blend, bounce, ease_out, gradient, pulse

    t = Tween(0, 100, start=10, frames=20, ease=ease_out)
    assert t.value(10) == 0 and t.value(30) == 100 and t.value(20) > 50 and t.done(30)
    assert t.retarget(0, 20).begin == t.value(20)
    assert blend("#000000", "#ffffff", 0.5) == "#808080"
    assert blend("$bg", "$fg", 0) == "#1a1b26"  # tokens viram a cor do tema
    assert gradient(("#000000", "#ffffff"), 3) == ["#000000", "#808080", "#ffffff"]
    assert pulse(0) == 0 and round(pulse(15, 30), 6) == 1 and bounce(1) == 1


def test_visual_widgets():
    from datetime import date

    from tela import BigText, Calendar, Diff, LineChart, Paginator
    from tela.widgets.visual import BrailleCanvas

    c = BrailleCanvas(1, 1)
    c.line(0, 0, 1, 3)
    assert c.rows_text()[0] != "⠀"
    chart = render_to_string(LineChart([[0, 1, 0, 1]], labels=False), 10, 2)
    assert any(ord(ch) >= 0x2800 for ch in chart)
    assert render_to_string(BigText("1"), 3, 5).splitlines()[0] == " █"
    assert render_to_string(Paginator(1, 3), 10, 1) == "○ ● ○"
    assert render_to_string(Paginator(1, 3, kind="numbers"), 10, 1) == "2/3"
    buf = render(Calendar(2026, 11, selected=23, today=date(2026, 11, 1), id="cal"), 28, 8)
    assert "november 2026" in buf.lines()[0] and any(t == ("cal", 23) for t, _ in buf.regions)
    assert render_to_string(Diff("a\nb", "a\nc"), 20, 4).splitlines()[1:] == [" a", "-b", "+c"]
    cells = render(Progress(1, gradient=("$primary", "$success"), width=5), 5, 1).styles
    assert cells[0][0] != cells[4][0]  # degradê: a primeira e a última célula têm cores diferentes


def test_default_border_is_configurable():
    from tela import FormField, default_border, set_border

    try:
        set_border("square")
        assert render_to_string(Panel("oi", title="T"), 10, 3).splitlines()[0] == "┌─ T ────┐"
        assert render_to_string(Box("x", border=True), 3, 3).splitlines()[0] == "┌─┐"
        assert "└" in render_to_string(FormField("A", Input("b")), 10, 4)
        assert render_to_string(Box("x", border="double"), 3, 3).startswith("╔")  # explícito vence
        App(0, lambda m, msg: m, lambda m: Text(""), border="heavy")
        assert default_border() == "heavy"
        with pytest.raises(ValueError, match="borda desconhecida"):
            set_border("nope")
    finally:
        set_border("rounded")


# ---------------------------------------------------------------- rodada 4: flutuantes, autocomplete, controles


def test_autocomplete_floats_filters_and_accepts():
    from tela import Autocomplete, Suggest

    items = [("Accept", "mídia"), ("Accept-Charset", "caracteres"), ("Authorization", "credenciais")]
    s = Suggest()
    for k in "Acc":
        s = s.handle(Key(k), items)
    assert [m[0] for m in s.matches(items)] == ["Accept", "Accept-Charset"]
    ui = col(Autocomplete(s, items, id="ac"), Text("linha de baixo"), Text("outra"))
    buf = render(ui, 40, 3)
    assert buf.lines()[1].startswith(" Accept") and "mídia" in buf.lines()[1]  # flutua por cima da linha de baixo
    assert buf.target_at(2, 2) == ("ac", 1)
    s = s.handle(Key("down"), items).handle(Key("enter"), items)
    assert s.value == "Accept-Charset" and not s.showing(items)
    assert s.handle(Key("x"), items).open  # digitar reabre
    fuzzy = Suggest(fuzzy=True).handle(Key("t"), ["Python", "Rust"]).handle(Key("n"), ["Python", "Rust"])
    assert [m[0] for m in fuzzy.matches(["Python", "Rust"])] == ["Python"]
    above = render(col(Text("a"), Text("b"), Text("c"), Autocomplete(s.handle(Key("-"), items).set(
        field=s.field.set(value="Acc", cursor=3), open=True), items)), 40, 4)
    assert "Accept" in above.lines()[1]  # sem espaço embaixo: abre para cima


def test_select_dropdown_floats_without_pushing_layout():
    ui = col(Select(["um", "dois", "três"], 1, open=True, id="s"), Text("abaixo"))
    assert ui.measure(20)[1] == 2
    buf = render(ui, 20, 5)
    assert buf.lines()[1:4] == ["   um", " › dois", "   três"] and buf.target_at(1, 3) == ("s", 2)


def test_slider_tags_breadcrumbs():
    from tela import Breadcrumbs, Slider, Tags, TagsState, slide

    assert render_to_string(Slider(0.7, minimum=0, maximum=1), 20, 1).endswith(" 0.7")
    assert slide(50, Key("right"), step=5) == 55 and slide(98, Key("right"), step=5) == 100
    assert slide(50, Key("home")) == 0
    buf = render(Slider(50, id="v", label=False), 11, 1)
    assert buf.target_at(0, 0) == ("v", 0.0) and buf.target_at(10, 0) == ("v", 100.0)
    t = TagsState()
    for k in ["a", "enter", "b", ",", "b", "enter", "x", "backspace", "backspace"]:
        t = t.handle(Key(k))
    assert t.tags == ("a",)  # "b" duplicado é ignorado; ⌫ no campo vazio apaga a última
    assert render_to_string(Tags(TagsState(tags=("py",)), focused=False), 20, 1) == " py ×"
    crumbs = render(Breadcrumbs(["a", "bb", "c"], id="p"), 20, 1)
    assert crumbs.lines() == ["a › bb › c"] and crumbs.target_at(5, 0) == ("p", 1)


def test_json_view_shimmer_paste_and_copy():
    from tela import JsonView, Paste, Shimmer, Update, copy, json_tree
    from tela.core.keys import KeyParser
    from tela.testing import Tester

    data = {"users": [{"id": 1}], "ok": True}
    rows = flatten_tree(json_tree(data), {"$.users", "$.users[0]"})
    assert [r.node.key for r in rows] == ["$.users", "$.users[0]", "$.users[0].id", "$.ok"]
    assert "id: 1" in render_to_string(JsonView(data, 0, {"$.users", "$.users[0]"}), 30, 4)
    assert render_to_string(Shimmer("oi", 3), 5, 1) == "oi"
    p = KeyParser()
    assert p.feed(b"a\x1b[200~ol\xc3\xa1\nmun") == [Key("a")]  # colagem ainda aberta
    assert p.feed(b"do\x1b[201~b") == [Paste("olá\nmundo"), Key("b")]
    assert Field("ab", 1).handle(Paste("X\nY")).value == "aX Yb"
    assert Field("", allowed=r"[0-9]", max_length=3).handle(Paste("1a2b3c4")).value == "123"
    update = Update()
    update.key("c")(lambda m: (m, copy("texto")))
    t = Tester(App(0, update, lambda m: Text("x")))
    t.press("c")
    assert t.app.copied == "texto"
