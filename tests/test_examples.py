"""Os exemplos sobem, respondem às teclas e desenham (sem terminal)."""

import importlib.util
import sys
from pathlib import Path

from tela import App
from tela.testing import Tester

EXAMPLES = Path(__file__).parent.parent / "examples"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"example_{name}", EXAMPLES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_pomodoro_counts_down_and_switches_to_break():
    p = load("pomodoro")
    t = Tester(App(p.Pomodoro(), p.update, p.view, subscriptions=p.subscriptions), (80, 24))
    assert "█" in t.screen() and p.subscriptions(t.model) == []  # relógio grande na tela, parado
    t.press("left", " ")
    assert t.model.minutes == 24 and t.model.running and len(p.subscriptions(t.model)) == 1
    t.send(p.Second())
    assert t.model.left == 24 * 60 - 1
    t.app.model = t.model.set(left=1)
    t.send(p.Second())
    assert t.model.resting and t.model.done == 1 and "hora da pausa" in t.toasts[-1]
    assert "pausa" in t.screen()


def test_explorer_browses_filters_and_copies(tmp_path, monkeypatch):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('oi')\n")
    (tmp_path / "LEIAME.md").write_text("# Título\n")
    e = load("explorer")
    monkeypatch.setattr(e, "ROOT", tmp_path)
    t = Tester(App(e.Explorer(), e.update, e.view), (100, 24))
    assert "src/" in t.screen() and "LEIAME.md" in t.screen()
    t.press("enter", "down")
    assert "main.py" in t.screen() and "print" in t.screen()  # abriu a pasta e mostra a prévia
    t.press("c")
    assert t.app.copied == str(tmp_path / "src" / "main.py")
    t.press("/").type("leia").press("enter")
    assert "main.py" not in t.screen().split("arquivos")[1].split("LEIAME")[0]


def test_monitor_renders_and_sorts():
    m = load("monitor")
    t = Tester(App(m.Monitor(), m.update, m.view), (110, 34))
    for used in ((10, 100), (60, 200)):
        t.send(m.Sample(used, 0.5, 16.0, 1.2, (("1", "init", "12", "1"), ("7", "python", "300", "4"))))
    assert t.model.cpu[-1] == 0.5 and "python" in t.screen() and "50%" in t.screen()
    assert m.sorted_processes(t.model)[0][1] == "python"  # mais memória primeiro
    t.press("s")
    assert t.model.sort[0] == 3
    assert isinstance(m.sample(), m.Sample)
