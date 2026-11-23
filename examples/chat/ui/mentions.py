"""Menções com @: índice dos arquivos do projeto, busca e anexos no prompt."""

from __future__ import annotations

import fnmatch
import os
import re
import time
from pathlib import Path

from ..agent.config import ROOT

MAX_INDEX = 5000
INDEX_TTL = 2.0  # segundos até varrer a pasta de novo (arquivos novos aparecem no @)
MAX_MENTIONS = 10
MAX_FILE_BYTES = 20_000
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", ".pytest_cache",
             ".ruff_cache", "dist", "build"}
# nunca anexar segredos, mesmo citados (o mesmo cuidado do FileSystem do harness)
SECRET_PATTERNS = (".env", ".env.*", "*.pem", "*.key", "secrets*", "id_rsa*", "id_ed25519*")

MENTION = re.compile(r"(?:^|(?<=\s))@(\S*)$")
MENTIONED = re.compile(r"(?:^|(?<=\s))@(\S+)")

_index: tuple[float, tuple[str, ...]] = (0.0, ())


def project_files() -> tuple[str, ...]:
    """Arquivos do projeto, varridos de novo quando a lista tem mais de INDEX_TTL segundos."""
    global _index
    stamp = _index[0]
    now = time.monotonic()
    if now - stamp > INDEX_TTL or not stamp:
        _index = (now, _scan_files())
    return _index[1]


def refresh_files() -> None:
    """Força a próxima chamada de project_files() a varrer a pasta de novo."""
    global _index
    _index = (0.0, ())


def _scan_files() -> tuple[str, ...]:
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        rel = Path(dirpath).relative_to(ROOT)
        out += [str(rel / f) if rel.parts else f for f in sorted(filenames) if not f.startswith(".")]
        if len(out) >= MAX_INDEX:
            break
    return tuple(out[:MAX_INDEX])


def mention_at_cursor(draft: str, cursor: int) -> re.Match | None:
    """A menção sendo digitada antes do cursor ("veja @src/ap|")."""
    return MENTION.search(draft[:cursor])


def match_files(query: str) -> list[str]:
    """Arquivos que contêm `query`; os que começam com ela (no caminho ou no nome) vêm primeiro."""
    q = query.lower()
    hits = [f for f in project_files() if q in f.lower()]

    def rank(f: str) -> tuple[bool, int]:
        lower = f.lower()
        return (not (lower.startswith(q) or Path(lower).name.startswith(q)), len(f))

    return sorted(hits, key=rank)


def _readable(name: str) -> Path | None:
    """Caminho do arquivo citado, se estiver dentro do projeto e não for segredo."""
    path = (ROOT / name).resolve()
    if ROOT not in path.parents or not path.is_file():
        return None
    if any(fnmatch.fnmatch(path.name, p) for p in SECRET_PATTERNS):
        return None
    return path


def attach_files(prompt: str) -> tuple[str, list[tuple[str, int]]]:
    """Junta ao prompt o conteúdo dos arquivos citados com @. Devolve (prompt, [(arquivo, linhas)])."""
    blocks, read = [], []
    for name in dict.fromkeys(MENTIONED.findall(prompt)):
        if len(read) >= MAX_MENTIONS:
            break
        path = _readable(name)
        if path is None:
            continue
        text = path.read_bytes()[:MAX_FILE_BYTES].decode("utf-8", errors="replace")
        blocks.append(f'<arquivo caminho="{name}">\n{text}\n</arquivo>')
        read.append((name, text.count("\n") + 1))
    if not blocks:
        return prompt, []
    return prompt + "\n\n" + "\n\n".join(blocks), read
