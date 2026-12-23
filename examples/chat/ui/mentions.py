"""@ mentions: index of the project files, search and attachments in the prompt."""

from __future__ import annotations

import fnmatch
import os
import re
import time
from pathlib import Path

MAX_INDEX = 5000
INDEX_TTL = 2.0  # seconds until the folder is scanned again (new files show up in @)
MAX_MENTIONS = 10
MAX_FILE_BYTES = 20_000
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", ".pytest_cache",
             ".ruff_cache", "dist", "build"}
# never attach secrets, even when mentioned: matched, lowercased, against every part of the path
SECRET_PATTERNS = (".env*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ecdsa*", "id_ed25519*", ".aws", ".ssh",
                   ".gnupg", ".git", ".netrc", ".npmrc", ".pypirc", "secrets*", "credentials*")

MENTION = re.compile(r"(?:^|(?<=\s))@(\S*)$")
MENTIONED = re.compile(r"(?:^|(?<=\s))@(\S+)")

_index: dict[Path, tuple[float, tuple[str, ...]]] = {}  # project folder: when it was scanned, its files


def project_files(root: Path) -> tuple[str, ...]:
    """Files of the project, scanned again when the list is older than INDEX_TTL seconds."""
    now = time.monotonic()
    kept = _index.get(root)
    if kept is None or now - kept[0] > INDEX_TTL:
        kept = _index[root] = (now, _scan_files(root))
    return kept[1]


def refresh_files() -> None:
    """Force the next project_files() call to scan the folder again."""
    _index.clear()


def _scan_files(root: Path) -> tuple[str, ...]:
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        rel = Path(dirpath).relative_to(root)
        out += [str(rel / f) if rel.parts else f for f in sorted(filenames) if not f.startswith(".")]
        if len(out) >= MAX_INDEX:
            break
    return tuple(out[:MAX_INDEX])


def mention_at_cursor(draft: str, cursor: int) -> re.Match | None:
    """The mention being typed before the cursor ("see @src/ap|")."""
    return MENTION.search(draft[:cursor])


def match_files(root: Path, query: str) -> list[str]:
    """Files that contain `query`; those starting with it (in the path or the name) come first."""
    q = query.lower()
    hits = [f for f in project_files(root) if q in f.lower()]

    def rank(f: str) -> tuple[bool, int]:
        lower = f.lower()
        return (not (lower.startswith(q) or Path(lower).name.startswith(q)), len(f))

    return sorted(hits, key=rank)


def _secret(parts: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(part.lower(), p) for part in parts for p in SECRET_PATTERNS)


def _readable(root: Path, name: str) -> Path | None:
    """Path of the mentioned file, if it is inside the project and not a secret (as typed or after symlinks)."""
    root = root.resolve()
    path = (root / name).resolve()
    if root not in path.parents or not path.is_file():
        return None
    if _secret(Path(name).parts) or _secret(path.relative_to(root).parts):
        return None
    return path


def attach_files(root: Path, prompt: str) -> tuple[str, list[tuple[str, int]]]:
    """Add to the prompt the content of the files mentioned with @. Returns (prompt, [(file, lines)])."""
    blocks, read = [], []
    for name in dict.fromkeys(MENTIONED.findall(prompt)):
        if len(read) >= MAX_MENTIONS:
            break
        path = _readable(root, name)
        if path is None:
            continue
        with path.open("rb") as f:
            text = f.read(MAX_FILE_BYTES).decode("utf-8", errors="replace")
        blocks.append(f'<file path="{name}">\n{text}\n</file>')
        read.append((name, len(text.splitlines())))
    if not blocks:
        return prompt, []
    return prompt + "\n\n" + "\n\n".join(blocks), read
