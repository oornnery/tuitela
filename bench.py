"""Mede o custo por frame: montar a view + layout + render + diff.

Cenário: tabela com 5 mil linhas numa tela 160x50, com a seleção andando
uma linha por frame (o caso típico de rolar uma lista).
"""

import time

from tela import Panel, Table, Text, col, diff, render, row, spacer

W, H, FRAMES = 160, 50, 300
ROWS = [[f"rota-{i:05d}", f"10.0.{i % 255}.{i % 7}", f"{(i * 37) % 100}%", "ok" if i % 9 else "alta"] for i in range(5000)]

def view(sel: int):
    return col(
        row(Text("tela bench", style="bold $primary"), spacer(), Text(f"linha {sel}")),
        Panel(Table(["rota", "ip", "carga", "status"], ROWS, selected=sel, zebra=True), title="rotas", grow=1),
        Text("rodapé", style="$muted"),
    )


def main() -> None:
    prev = None
    t_render = t_diff = 0.0
    total_bytes = 0
    for f in range(FRAMES):
        t0 = time.perf_counter()
        buf = render(view(f), W, H)
        t1 = time.perf_counter()
        out = diff(prev, buf)
        t2 = time.perf_counter()
        if f:  # ignora o primeiro frame (completo)
            t_render += t1 - t0
            t_diff += t2 - t1
            total_bytes += len(out.encode())
        prev = buf
    n = FRAMES - 1
    per = (t_render + t_diff) / n * 1000
    print(f"tela {W}x{H}, {len(ROWS)} linhas, {n} frames")
    print(f"  view+layout+render: {t_render / n * 1000:6.2f} ms/frame")
    print(f"  diff:               {t_diff / n * 1000:6.2f} ms/frame")
    print(f"  total:              {per:6.2f} ms/frame  (~{1000 / per:.0f} fps)")
    print(f"  saída média:        {total_bytes / n:6.0f} bytes/frame")


if __name__ == "__main__":
    main()
