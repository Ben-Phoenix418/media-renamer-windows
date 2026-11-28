"""Pure filesystem logic: scanning, natural sorting, name validation, collisions.

No Qt imports here so it can be unit-tested in isolation.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# Animated GIFs play like silent videos in mpv.
MEDIA_EXTS = frozenset(
    {
        ".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv", ".flv",
        ".mpg", ".mpeg", ".ts", ".m2ts", ".mts", ".3gp", ".ogv", ".gif",
    }
)

_INVALID_CHARS = set('<>:"/\\|?*')
_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_NUM_SPLIT = re.compile(r"(\d+)")


def natural_key(text: str) -> list:
    """Sort key so that 'clip2' < 'clip10' (case-insensitive)."""
    return [int(part) if part.isdigit() else part.casefold() for part in _NUM_SPLIT.split(text)]


def is_media(path: Path) -> bool:
    return path.suffix.lower() in MEDIA_EXTS


def scan(folder: Path, recursive: bool = True) -> list[Path]:
    """Return video and GIF files under *folder*, naturally sorted by relative path.

    Hidden files and hidden directories (dot-prefixed) are skipped.
    """
    folder = Path(folder)
    found: list[Path] = []
    if recursive:
        for root, dirs, names in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in names:
                p = Path(root) / name
                if not name.startswith(".") and is_media(p):
                    found.append(p)
    else:
        for p in folder.iterdir():
            if p.is_file() and not p.name.startswith(".") and is_media(p):
                found.append(p)

    def key(p: Path):
        rel = p.relative_to(folder)
        # Files in the top folder first, then subfolders, each naturally sorted.
        return [natural_key(part) for part in rel.parts[:-1]], natural_key(rel.name)

    found.sort(key=lambda p: (len(p.relative_to(folder).parts) > 1, key(p)))
    return found


def validate_name(stem: str) -> str | None:
    """Return a human-readable error if *stem* is not a usable file name, else None.

    Follows Windows (NTFS) naming rules.
    """
    if not stem or not stem.strip():
        return "Name is empty"
    bad = sorted({c for c in stem if c in _INVALID_CHARS or ord(c) < 32})
    if bad:
        shown = " ".join(repr(c)[1:-1] for c in bad)
        return f"Name contains invalid characters: {shown}"
    if stem != stem.rstrip(" ."):
        return "Name cannot end with a space or a dot"
    if stem.split(".")[0].strip().upper() in _RESERVED:
        return f"'{stem}' is a reserved name on Windows"
    if stem in {".", ".."}:
        return "Invalid name"
    if len(stem.encode("utf-8")) > 240:
        return "Name is too long"
    return None


def target_for(path: Path, stem: str) -> Path:
    """New path in the same folder, keeping the original extension."""
    return path.with_name(stem + path.suffix)


def _norm(p: Path) -> str:
    return os.path.normcase(os.path.abspath(p))


def collides(src: Path, dst: Path, reserved: set[Path] | frozenset[Path] = frozenset()) -> bool:
    """True if renaming *src* to *dst* would clobber something.

    *reserved* holds targets of renames that are queued but not done yet.
    A case-only rename of the same file (on case-insensitive filesystems) is allowed.
    """
    if _norm(dst) in {_norm(r) for r in reserved}:
        return True
    if not os.path.lexists(dst):
        return False
    try:
        return not os.path.samefile(src, dst)
    except OSError:
        return True
