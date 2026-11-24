"""Run every Python block of the READMEs headless: `uv run python scripts/check_readme.py`.

The blocks of one README run in order in one namespace that starts with `from tuitela import *`, so a block can
use what an earlier one defined. `App.run()` draws the app once in a `Tester` instead of taking the terminal (a run
with an autopilot stays real, headless). Snapshots are written to a temporary folder. A block that raises fails
the check, and so does a README whose counter differs from `examples/counter.py`.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tuitela import App  # noqa: E402
from tuitela.testing import Tester  # noqa: E402

READMES = ("README.md", "README.pt-BR.md")
VERBATIM = ROOT / "examples" / "counter.py"  # the first app, shown whole in each README
BLOCK = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)
SIZE = (80, 24)
REAL_RUN = App.run


def headless_run(app: App, *, autopilot=None, headless: bool = False, size: tuple[int, int] = SIZE):
    """`App.run` for the check: one frame in a Tester, or the real loop when an autopilot drives it."""
    if autopilot is not None:
        return REAL_RUN(app, autopilot=autopilot, headless=True, size=size)
    return Tester(app, size).model


def run_block(code: str, where: str, namespace: dict) -> bool:
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(code, where, "exec"), namespace)  # noqa: S102  (the README's own code, the point of the check)
    except Exception:  # noqa: BLE001  (any error in a block is a failure to report, then the next block runs)
        print(f"FAIL {where}")
        traceback.print_exc()
        return False
    return True


def check(path: Path) -> tuple[int, int]:
    """(blocks, failures) of one README."""
    text = path.read_text(encoding="utf-8")
    failures = 0 if VERBATIM.read_text(encoding="utf-8") in text else 1
    if failures:
        print(f"FAIL {path.name}: the first app is not examples/counter.py verbatim")
    namespace: dict = {"__name__": "__main__"}  # the counter's `if __name__ == "__main__":` runs too
    exec("from tuitela import *", namespace)  # noqa: S102
    blocks = list(BLOCK.finditer(text))
    for match in blocks:
        line = text.count("\n", 0, match.start()) + 2
        failures += not run_block(match.group(1), f"{path.name}:{line}", namespace)
    return len(blocks), failures


def main() -> int:
    App.run = headless_run
    os.environ["TUITELA_UPDATE_SNAPSHOTS"] = "1"  # `assert_snapshot` writes its file instead of failing
    total = failed = 0
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        for name in READMES:
            blocks, failures = check(ROOT / name)
            total, failed = total + blocks, failed + failures
            print(f"{name}: {blocks} blocks, {failures} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
