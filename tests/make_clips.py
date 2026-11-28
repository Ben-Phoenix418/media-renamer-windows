"""Generate the sample clips used by tests/e2e_gui.py (needs ffmpeg on PATH).

Usage:  python tests/make_clips.py <output-folder>
"""
import shutil
import subprocess
import sys
from pathlib import Path

CLIPS = [  # (path, seconds, tone Hz or None for no audio)
    ("clip1.mp4", 4, 300),
    ("clip2.mkv", 4, 400),
    ("clip10.webm", 40, 500),  # long enough for the +/-30 s seek checks
    ("clip11.gif", 2, None),  # animated GIF, shorter than the loop check
    ("clip12.gif", 0, None),  # still, single-frame GIF
    ("sub/clip3.mp4", 4, 600),
]


def main() -> int:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        sys.exit("ffmpeg not found on PATH (e.g. `winget install Gyan.FFmpeg`).")
    out = Path(sys.argv[1])
    for rel, secs, hz in CLIPS:
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        cmd = [ffmpeg, "-loglevel", "error", "-y"]
        if secs == 0:  # one still frame
            cmd += ["-f", "lavfi", "-i", "testsrc=size=320x180", "-frames:v", "1"]
        elif rel.endswith(".gif"):
            cmd += ["-f", "lavfi", "-i", f"testsrc=duration={secs}:size=320x180:rate=10"]
        else:
            cmd += ["-f", "lavfi", "-i", f"testsrc=duration={secs}:size=640x360:rate=25"]
        if hz is not None:
            cmd += ["-f", "lavfi", "-i", f"sine=frequency={hz}:duration={secs}", "-shortest"]
        subprocess.run(cmd + [str(dst)], check=True)
        print("made", dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
