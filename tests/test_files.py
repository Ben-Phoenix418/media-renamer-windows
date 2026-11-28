from pathlib import Path

import pytest

from renamer.files import collides, natural_key, scan, target_for, validate_name


def touch(p: Path) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")
    return p


def test_natural_sort():
    names = ["clip10.mp4", "clip2.mp4", "Clip1.mp4", "clip2b.mp4"]
    assert sorted(names, key=natural_key) == ["Clip1.mp4", "clip2.mp4", "clip2b.mp4", "clip10.mp4"]


def test_scan_filters_and_orders(tmp_path):
    for n in ["b10.mkv", "b2.MP4", "notes.txt", ".hidden.mp4", "a.webm", "b3.gif", "c.GIF", "pic.png"]:
        touch(tmp_path / n)
    touch(tmp_path / "sub" / "c1.avi")
    touch(tmp_path / ".git" / "x.mp4")

    flat = [p.name for p in scan(tmp_path, recursive=False)]
    assert flat == ["a.webm", "b2.MP4", "b3.gif", "b10.mkv", "c.GIF"]

    deep = [p.relative_to(tmp_path).as_posix() for p in scan(tmp_path, recursive=True)]
    assert deep == ["a.webm", "b2.MP4", "b3.gif", "b10.mkv", "c.GIF", "sub/c1.avi"]


@pytest.mark.parametrize(
    "stem",
    ["", "   ", "a/b", "a\\b", "what?", "a:b", 'quo"te', "trail.", "trail ", "CON", "nul", "com1.backup", "tab\there"],
)
def test_validate_rejects(stem):
    assert validate_name(stem) is not None


@pytest.mark.parametrize("stem", ["Holiday 2024 - Day 1", "ñandú", "a.b.c", "con-artist", "x"])
def test_validate_accepts(stem):
    assert validate_name(stem) is None


def test_target_keeps_suffix_and_folder(tmp_path):
    src = tmp_path / "sub" / "old.name.MKV"
    assert target_for(src, "new") == tmp_path / "sub" / "new.MKV"


def test_collides_existing(tmp_path):
    a = touch(tmp_path / "a.mp4")
    b = touch(tmp_path / "b.mp4")
    assert collides(a, b)
    assert not collides(a, tmp_path / "c.mp4")


def test_collides_with_pending_target(tmp_path):
    a = touch(tmp_path / "a.mp4")
    assert collides(a, tmp_path / "c.mp4", reserved={tmp_path / "c.mp4"})


def test_case_only_rename_of_same_file_allowed(tmp_path):
    a = touch(tmp_path / "a.mp4")
    # Same path (or same file on a case-insensitive FS) is not a collision.
    assert not collides(a, a)
    assert not collides(a, tmp_path / "A.mp4")
