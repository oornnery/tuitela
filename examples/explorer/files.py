"""The file system side of the explorer: listing, scanning, sizes and the guarded create/rename/delete.

Every change stays inside the opened folder (the root): a path is refused when it is the root itself, when it is
not under the root, or when its folder resolves (through a symlink) to a place outside it. Links are never followed:
a link is listed, renamed and deleted as a link.
"""

from __future__ import annotations

import os
import shutil
import stat
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

SKIP = frozenset({"__pycache__", "node_modules", ".venv", ".git", "dist", "build"})  # hidden like dotfiles
SORTS = ("name", "size", "modified", "type")
MAX_ENTRIES = 300  # entries listed per folder
MAX_FILES = 50_000  # files the background scan indexes (search and finder)
KB = 1024


def visible(name: str, hidden: bool) -> bool:
    return hidden or (not name.startswith(".") and name not in SKIP)


def safe_lstat(path: Path) -> os.stat_result | None:
    try:
        return path.lstat()
    except OSError:
        return None


def is_folder(path: Path) -> bool:
    """A real folder: a link to a folder is not opened (it may lead out of the root, or into a loop)."""
    return path.is_dir() and not path.is_symlink()


def sort_key(sort: str):
    def key(path: Path) -> tuple:
        info = safe_lstat(path)
        folder = is_folder(path)
        size, mtime = (info.st_size, info.st_mtime) if info else (0, 0.0)
        # a folder's own size depends on the file system (4096 on ext4, grows with its entries on APFS): folders
        # sorted by size stay in name order
        by = {"size": 0 if folder else -size, "modified": -mtime, "type": path.suffix.lower()}.get(sort, "")
        return not folder, by, path.name.lower()

    return key


def listing(path: Path, hidden: bool = False, sort: str = "name") -> list[Path]:
    """Folders first, then by `sort`; up to MAX_ENTRIES."""
    try:
        entries = [e for e in path.iterdir() if visible(e.name, hidden)]
    except OSError:
        return []
    return sorted(entries, key=sort_key(sort))[:MAX_ENTRIES]


def key_of(root: Path, path: Path) -> str:
    """The tree key of `path`: relative to the root, with "/" on every system (Windows too)."""
    return path.relative_to(root).as_posix()


def scan(root: Path, hidden: bool = False) -> tuple[str, ...]:
    """Every file under `root` (relative paths), up to MAX_FILES. Runs in a background job."""
    found: list[str] = []
    for folder, dirs, names in os.walk(root):  # os.walk does not follow links to folders
        dirs[:] = sorted(d for d in dirs if visible(d, hidden))
        base = Path(folder)
        found += [key_of(root, base / n) for n in sorted(names) if visible(n, hidden)]
        if len(found) >= MAX_FILES:
            break
    return tuple(found[:MAX_FILES])


def folders_of(key: str) -> set[str]:
    """The folders that hold `key` ("a/b/c.py" -> {"a", "a/b"})."""
    parts = PurePosixPath(key).parts
    return {"/".join(parts[:i]) for i in range(1, len(parts))}


def folder_size(root: Path, key: str) -> tuple[str, int]:
    """(key, bytes) of everything under the folder, links counted as links. Runs in a background job."""
    total = 0
    for folder, _, names in os.walk(root / key):
        for name in names:
            info = safe_lstat(Path(folder) / name)
            total += info.st_size if info else 0
    return key, total


def human(n: float) -> str:
    """1536 -> "1.5 KB"."""
    for unit in ("B", "KB", "MB", "GB"):
        if n < KB:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= KB
    return f"{n:.1f} TB"


# ---------------------------------------------------------------- info


@dataclass(frozen=True)
class Info:
    kind: str  # "folder", "file", "link"
    size: int
    mode: str  # "-rw-r--r--"
    modified: str
    target: str = ""  # where a link points


def info(path: Path) -> Info | None:
    st = safe_lstat(path)
    if st is None:
        return None
    modified = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
    if stat.S_ISLNK(st.st_mode):
        return Info("link", st.st_size, stat.filemode(st.st_mode), modified, os.readlink(path))
    return Info("folder" if stat.S_ISDIR(st.st_mode) else "file", st.st_size, stat.filemode(st.st_mode), modified)


def inside(root: Path, path: Path) -> bool:
    """`path` resolves to a place under `root` (following links: used before reading a link's target)."""
    return Path(os.path.realpath(path)).is_relative_to(os.path.realpath(root))


# ---------------------------------------------------------------- changes


def checked_name(name: str) -> str:
    """One path component: no separators, not "." or ".."; raises ValueError with the reason."""
    name = name.strip()
    if not name or name in (".", "..") or "/" in name or "\0" in name or (os.altsep and os.altsep in name):
        raise ValueError(f"not a valid name: {name!r}")
    return name


def guarded(root: Path, path: Path) -> Path:
    """`path` itself (not followed) if it may be changed: under the root, not the root, its folder inside it."""
    if path == root or not path.is_relative_to(root) or not inside(root, path.parent):
        raise ValueError(f"{path.name or path} is outside the opened folder")
    return path


def create(root: Path, folder: Path, name: str) -> Path:
    """A new empty file, or a folder when `name` ends with "/"; never replaces anything."""
    make_folder = name.strip().endswith("/")
    path = guarded(root, folder / checked_name(name.strip().rstrip("/")))
    if os.path.lexists(path):
        raise FileExistsError(f"{path.name} already exists")
    if make_folder:
        path.mkdir()
    else:
        path.open("x").close()
    return path


def rename(root: Path, path: Path, name: str) -> Path:
    new = guarded(root, path.parent / checked_name(name))
    guarded(root, path)
    if os.path.lexists(new):
        raise FileExistsError(f"{new.name} already exists")
    path.rename(new)
    return new


def delete(root: Path, path: Path) -> None:
    """Remove a file, a link (not what it points to) or a folder with everything in it."""
    guarded(root, path)
    if is_folder(path):
        shutil.rmtree(path)  # does not follow links inside the folder
    else:
        path.unlink()
