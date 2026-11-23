"""Mede o custo por frame: montar a view + layout + render + diff.

Cenário 1: tabela com 5 mil linhas numa tela 160x50, com a seleção andando
uma linha por frame (o caso típico de rolar uma lista).

Cenário 2: formulário 120x40 com muitos widgets pequenos (campos, checkboxes,
switches, botões) e texto com quebra de linha; o foco anda um campo por frame
e o campo focado recebe uma letra nova.

    uv run python bench.py           # resultado para ler
    uv run python bench.py --json    # resultado para máquina (os dois cenários)
"""

import argparse
import json
import time

from tela import Button, Checkbox, Grid, Input, Panel, Switch, Table, Text, col, diff, render, row, spacer

W, H, FRAMES = 160, 50, 300
ROWS = [
    [f"rota-{i:05d}", f"10.0.{i % 255}.{i % 7}", f"{(i * 37) % 100}%", "ok" if i % 9 else "alta"] for i in range(5000)
]

FORM_W, FORM_H = 120, 40
FORM_FIELDS = 24
FORM_COLUMNS = 3
FORM_TOGGLES = 12
LOREM = (
    "O tela desenha a árvore de nós inteira a cada mensagem e manda para o terminal só as células que mudaram. "
    "Este parágrafo existe para medir a quebra de linha do Text numa largura que não é múltipla do texto. "
)


def view(sel: int):
    return col(
        row(Text("tela bench", style="bold $primary"), spacer(), Text(f"linha {sel}")),
        Panel(Table(["rota", "ip", "carga", "status"], ROWS, selected=sel, zebra=True), title="rotas", grow=1),
        Text("rodapé", style="$muted"),
    )


def form_view(frame: int):
    focus = frame % FORM_FIELDS
    fields = [
        col(
            Text(f"campo {i:02d}", style="$muted"),
            Input("x" * ((frame + i) % 20), focused=i == focus, placeholder="vazio"),
        )
        for i in range(FORM_FIELDS)
    ]
    toggles = [
        Checkbox(f"opção {i}", i % 2 == frame % 2) if i % 2 else Switch(i % 3 == 0, f"aviso {i}")
        for i in range(FORM_TOGGLES)
    ]
    return col(
        row(Text("formulário", style="bold $primary"), spacer(), Text(f"foco {focus}")),
        Panel(Grid(*fields, columns=FORM_COLUMNS, gap=1), title="dados"),
        Panel(Grid(*toggles, columns=FORM_TOGGLES // 2), title="opções"),
        Panel(Text(LOREM * 4, style="$muted"), title="ajuda", grow=1),
        row(spacer(), Button("Cancelar"), Button("Salvar", variant="primary", focused=focus == 0), gap=2),
    )


def measure(build, width: int, height: int, frames: int) -> dict:
    """Roda `frames` frames e devolve os tempos médios (o primeiro, completo, fica de fora)."""
    prev = None
    t_render = t_diff = 0.0
    total_bytes = 0
    for f in range(frames):
        t0 = time.perf_counter()
        buf = render(build(f), width, height)
        t1 = time.perf_counter()
        out = diff(prev, buf)
        t2 = time.perf_counter()
        if f:  # ignora o primeiro frame (completo)
            t_render += t1 - t0
            t_diff += t2 - t1
            total_bytes += len(out.encode())
        prev = buf
    n = frames - 1
    total_ms = (t_render + t_diff) / n * 1000
    return {
        "width": width,
        "height": height,
        "frames": n,
        "render_ms": t_render / n * 1000,
        "diff_ms": t_diff / n * 1000,
        "total_ms": total_ms,
        "fps": 1000 / total_ms,
        "bytes_per_frame": total_bytes / n,
    }


def print_result(r: dict) -> None:
    print(f"  view+layout+render: {r['render_ms']:6.2f} ms/frame")
    print(f"  diff:               {r['diff_ms']:6.2f} ms/frame")
    print(f"  total:              {r['total_ms']:6.2f} ms/frame  (~{r['fps']:.0f} fps)")
    print(f"  saída média:        {r['bytes_per_frame']:6.0f} bytes/frame")


def main() -> None:
    parser = argparse.ArgumentParser(description="Custo por frame do tela.")
    parser.add_argument("--json", action="store_true", help="imprime os dois cenários em JSON")
    args = parser.parse_args()
    table = measure(view, W, H, FRAMES)
    form = measure(form_view, FORM_W, FORM_H, FRAMES)
    if args.json:
        results = {"table": {**table, "rows": len(ROWS)}, "form": {**form, "fields": FORM_FIELDS}}
        print(json.dumps(results, indent=2))
        return
    print(f"tela {W}x{H}, {len(ROWS)} linhas, {table['frames']} frames")
    print_result(table)
    print(f"formulário {FORM_W}x{FORM_H}, {FORM_FIELDS} campos, {form['frames']} frames")
    print_result(form)


if __name__ == "__main__":
    main()
