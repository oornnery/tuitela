"""`python -m examples.inline [name ...]`: run the named inline examples, or all of them in a row."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # makes `inline` importable from any folder

from inline import checklist, choose, confirm, masked, password, progress, spinner, table, text

EXAMPLES = {module.__name__.rsplit(".", 1)[-1]: module.demo
            for module in (confirm, choose, checklist, text, masked, password, progress, spinner, table)}


def main(names: list[str]) -> int:
    unknown = [n for n in names if n not in EXAMPLES]
    if unknown:
        print(f"unknown example: {', '.join(unknown)}; choose from: {' '.join(EXAMPLES)}", file=sys.stderr)
        return 2
    print("A plain script prints this line, then asks a few things inline.")
    for name in names or EXAMPLES:
        EXAMPLES[name]()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
