"""The `tuitela` command: the demo, or `tuitela tour FILE` to record a tour file (`tuitela.core.tours`).

    uv run tuitela                                   # the gallery
    uv run tuitela tour docs/tours/todo.toml         # record the tour: its cast, SVG, GIF and screenshots
    uv run tuitela tour docs/tours/todo.toml --out /tmp/tour
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .core.tours import TourError, read_tour, run_tour
from .demo import main as demo


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tuitela", description="The tuitela gallery, or a tour to record.")
    commands = parser.add_subparsers(dest="command")
    tour = commands.add_parser("tour", help="record a tour file (TOML): its cast, SVG, GIF and screenshots")
    tour.add_argument("file", type=Path)
    tour.add_argument("--out", type=Path, help="the folder its outputs go to (default: the tour file's folder)")
    return parser


def _shown(path: Path) -> str:
    return str(path.relative_to(Path.cwd())) if path.is_relative_to(Path.cwd()) else str(path)


def tour(file: Path, out: Path | None) -> int:
    """Record a tour file; a bad file or a step that fails ends with one line on stderr and exit code 1."""
    start = time.monotonic()
    try:
        recorded = read_tour(file, out)
        sys.stdout.write(f"recording {_shown(file)}...\n")
        sys.stdout.flush()  # before a long run, and before an error on stderr
        run_tour(recorded)
    except (TourError, OSError) as exc:
        sys.stderr.write(f"tuitela tour: {exc}\n")
        return 1
    files = ", ".join(_shown(p) for p in recorded.outputs)
    sys.stdout.write(f"wrote {files} in {time.monotonic() - start:.1f}s\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "tour":
        return tour(args.file, args.out)
    demo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
