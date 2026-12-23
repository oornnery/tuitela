"""Disk work of the editor: list the project, read, write atomically and search. These run in background jobs."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from tuitela.render.syntax import LANGUAGES, language

from .model import Hit

SKIP = {"__pycache__", "node_modules", ".venv", ".git", "dist", "build"}
MAX_FILES = 20_000  # files the finder indexes
MAX_BYTES = 5_000_000  # larger files are not opened
MAX_HITS = 500  # the project search stops here
PREVIEW_BYTES = 4_000  # what the finder's preview reads of a file

Stamp = tuple[int, int] | None  # change time and size of a file, None when there is none


def scan(root: Path) -> tuple[str, ...]:
    """The project's files, relative to `root`, without hidden folders and build output."""
    found: list[str] = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP)
        found += [os.path.relpath(os.path.join(folder, n), root) for n in sorted(names) if not n.startswith(".")]
        if len(found) >= MAX_FILES:
            break
    return tuple(found[:MAX_FILES])


def plain(path: Path, error: OSError) -> ValueError:
    """A disk error in words a person reads: no errno, no temporary name."""
    return ValueError(f"{path.name}: {(error.strerror or str(error)).lower()}")


def stamp(path: Path) -> Stamp:
    """What tells one version of a file from the next."""
    try:
        found = path.stat()
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size


def read(path: Path) -> tuple[Path, str, Stamp]:
    """The text of a UTF-8 file ("" for a new one) and its stamp; refuses folders and binary, huge or undecodable
    files with a clear error."""
    if path.is_dir():
        raise ValueError(f"{path.name} is a folder")
    seen = stamp(path)  # before the text: a change in between shows as one when the buffer is saved
    try:
        return path, decoded(path), seen
    except OSError as e:
        raise plain(path, e) from e


def decoded(path: Path) -> str:
    if path.exists() and path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name} is larger than {MAX_BYTES // 1_000_000} MB")
    data = path.read_bytes() if path.exists() else b""
    if b"\0" in data:
        raise ValueError(f"{path.name} looks like a binary file")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"{path.name} is not UTF-8 text") from e
    return text.replace("\r\n", "\n") if ends_in_crlf(data) else text


def ends_in_crlf(data: bytes) -> bool:
    """Every line ends as on Windows. The editor works with "\\n" and `replaced` puts these back; a file that mixes
    both is left as it is."""
    return b"\r\n" in data and b"\r\r\n" not in data and data.count(b"\r\n") == data.count(b"\n")


def head(path: Path) -> str:
    """The first bytes of a file as text, for a preview ("" when it cannot be read)."""
    try:
        with path.open("rb") as f:
            data = f.read(PREVIEW_BYTES)
    except OSError:
        return ""
    return "" if b"\0" in data else data.decode("utf-8", "replace")


def write(path: Path, text: str) -> tuple[Path, str, Stamp]:
    """Atomic write: a temporary file in the same folder, flushed to disk, then renamed over the target."""
    if not path.parent.is_dir():
        raise ValueError(f"there is no folder {path.parent}")
    try:
        return replaced(path, text)
    except OSError as e:
        raise plain(path, e) from e


def replaced(path: Path, text: str) -> tuple[Path, str, Stamp]:
    crlf = path.exists() and ends_in_crlf(path.read_bytes())
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as out:
            out.write(text.replace("\r\n", "\n").replace("\n", "\r\n") if crlf else text)
            out.flush()
            os.fsync(out.fileno())
        if path.exists():
            os.chmod(temp, path.stat().st_mode & 0o7777)
        written = stamp(Path(temp))  # of what was written, not of what is there a moment later
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return path, text, written


def write_all(items: tuple[tuple[Path, str], ...]) -> tuple[tuple[Path, str, Stamp], ...]:
    """Several atomic writes, one after the other (the first failure stops the rest)."""
    return tuple(write(path, text) for path, text in items)


def grep(root: Path, files: tuple[str, ...], pattern: str) -> tuple[Hit, ...]:
    """Lines of the project's text files that contain `pattern` (case-insensitive when it is all lowercase)."""
    hits: list[Hit] = []
    fold = pattern.islower()
    wanted = pattern.lower() if fold else pattern
    for name in files:
        for i, line in enumerate(searchable(root / name)):
            if wanted in (line.lower() if fold else line):
                hits.append(Hit(name, i + 1, line.strip()))
                if len(hits) >= MAX_HITS:
                    return tuple(hits)
    return tuple(hits)


def searchable(path: Path) -> list[str]:
    """The lines of a file the search reads: none for one too big, binary or that cannot be read."""
    try:
        if path.stat().st_size > MAX_BYTES:
            return []
        data = path.read_bytes()
    except OSError:
        return []
    return [] if b"\0" in data else data.decode("utf-8", "replace").split("\n")


def language_of(path: Path | None) -> str | None:
    """The highlighter's language for a file name ("main.py" -> "python"), or None."""
    found = language(path.suffix.lstrip(".")) if path is not None and path.suffix else None
    return next((name for name, lang in LANGUAGES.items() if lang is found), None) if found else None
