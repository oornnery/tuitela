"""The `tuitela` command: the demo alone, `tuitela tour FILE` to record a tour file."""

import sys
from pathlib import Path

import pytest

import tuitela.__main__ as cli

TODO = Path(__file__).parents[1] / "examples" / "todo.py"
needs_toml = pytest.mark.skipif(sys.version_info < (3, 11), reason="tour files are read with tomllib (3.11)")


def test_tuitela_alone_runs_the_demo(monkeypatch):
    ran = []

    def demo() -> None:
        ran.append("demo")

    monkeypatch.setattr(cli, "demo", demo)
    assert cli.main([]) == 0 and ran == ["demo"]


@needs_toml
def test_tour_records_the_file_and_names_what_it_wrote(tmp_path, capsys):
    tour = tmp_path / "quick.toml"
    tour.write_text(f'app = "{TODO.as_posix()}:Todos"\ncast = "quick.cast"\nsvg = "quick.svg"\n'
                    'steps = [{ press = "down" }]\n[tour]\ntyping = 0\nstep = 0\n', encoding="utf-8")
    out = tmp_path / "out"
    assert cli.main(["tour", str(tour), "--out", str(out)]) == 0
    assert (out / "quick.cast").exists() and (out / "quick.svg").exists()
    assert "quick.cast" in capsys.readouterr().out


@needs_toml
def test_a_bad_tour_file_exits_with_one_line(tmp_path, capsys):
    bad = tmp_path / "bad.toml"
    bad.write_text('app = "x.py:App"\ncast = "a.cast"\nsteps = [{ jump = 1 }]\n', encoding="utf-8")
    assert cli.main(["tour", str(bad)]) == 1
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "step 1: unknown step 'jump'" in err
    assert cli.main(["tour", str(tmp_path / "gone.toml")]) == 1


def test_an_unknown_command_is_a_usage_error():
    with pytest.raises(SystemExit) as exc:
        cli.main(["dance"])
    assert exc.value.code == 2
