"""End-to-end GUI test: drives the real app with simulated keystrokes.

Usage:  python tests/e2e_gui.py <clips-folder> [<output-folder>]

<clips-folder> must contain clip1.mp4, clip2.mkv, clip10.webm (>= 40 s long,
used for seeking), clip11.gif (animated, < 2.5 s), clip12.gif (one still frame)
and sub/clip3.mp4 (make them with tests/make_clips.py). They are copied to <output-folder>/work
first, so the originals are never renamed. Screenshots go to <output-folder>.
A real window opens for ~15 s; don't type while it runs.
Not collected by pytest (no test_ prefix).
"""
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from renamer import platform_setup  # noqa: E402

platform_setup.before_qt()
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv[:1])
platform_setup.after_qt()
from renamer.window import MainWindow  # noqa: E402

if len(sys.argv) < 2:
    sys.exit(__doc__)
SRC = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else SRC.parent
WORK = OUT / "work"
shutil.rmtree(WORK, ignore_errors=True)
shutil.copytree(SRC, WORK)

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""), flush=True)


def wait(ms):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def files():
    return sorted(p.relative_to(WORK).as_posix() for p in WORK.rglob("*") if p.is_file())


def mpv_path():
    return str(win.player._mpv.path).replace("\\", "/")


def shot(name):
    wait(400)
    target = OUT / f"{name}.png"
    # Grab real screen pixels so mpv's GPU-rendered video is included.
    g = win.frameGeometry()
    win.screen().grabWindow(0, g.x(), g.y(), g.width(), g.height()).save(str(target))


win = MainWindow(WORK)
win.show()
win.raise_()
win.activateWindow()
wait(2500)
e = win.edit

# 1. first file plays, box focused, text selected
check("first file loaded", win.state.index == 0 and e.text() == "clip1", e.text())
check("name box focused", win.focusWidget() is e and e.hasFocus(), f"win={win.focusWidget()} app={app.focusWidget()} active={win.isActiveWindow()}")
check("text fully selected", e.selectedText() == "clip1", e.selectedText())
check("suffix label", win.suffix.text() == ".mp4", win.suffix.text())
check("mpv playing clip1", mpv_path() and mpv_path().endswith("clip1.mp4"), str(mpv_path()))
_ta = win.player._mpv.time_pos
wait(500)
_tb = win.player._mpv.time_pos
check("mpv time advancing", _ta is not None and _tb is not None and _ta != _tb, f"{_ta} -> {_tb}")
shot("01_first")

# 2. type name, Enter -> renamed, next playing, box ready
QTest.keyClicks(e, "Intro")  # typing replaces selection
QTest.keyClick(e, Qt.Key.Key_Return)
wait(800)
check("renamed clip1 -> Intro.mp4", "Intro.mp4" in files() and "clip1.mp4" not in files(), files())
check("advanced to clip2", e.text() == "clip2" and e.selectedText() == "clip2", e.text())
check("mpv playing clip2", str(mpv_path()).endswith("clip2.mkv"), str(mpv_path()))
check("focus still in box", win.focusWidget() is e and e.hasFocus())
shot("02_second")

# 3. collision: name clip2 -> Intro (Intro.mkv doesn't exist; extension differs, so allowed)
#    use a real collision: rename clip2 -> clip10? clip10.mkv doesn't exist either.
#    Make one: create a decoy file clip2's target.
(WORK / "Taken.mkv").write_bytes(b"")
QTest.keyClicks(e, "Taken")
QTest.keyClick(e, Qt.Key.Key_Return)
wait(300)
check("collision blocked (still on clip2)", win.state.index == 1 and e.text() == "Taken", e.text())
check("collision error shown", "already exists" in win.status_label.text(), win.status_label.text())
check("clip2 untouched", "clip2.mkv" in files())
shot("03_collision")
(WORK / "Taken.mkv").unlink()

# 4. invalid name
e.selectAll()
QTest.keyClicks(e, "bad:name")
QTest.keyClick(e, Qt.Key.Key_Return)
wait(200)
check("invalid name blocked", win.state.index == 1 and "invalid" in win.status_label.text().lower(),
      win.status_label.text())

# 5. Esc resets the box
QTest.keyClick(e, Qt.Key.Key_Escape)
check("Esc restores stem + selection", e.text() == "clip2" and e.selectedText() == "clip2", e.text())

# 6. unchanged Enter -> skip
QTest.keyClick(e, Qt.Key.Key_Return)
wait(500)
check("unchanged Enter skips to clip10", e.text() == "clip10", e.text())
check("clip2 not renamed", "clip2.mkv" in files())

# 7. PgUp back, PgDn forward
QTest.keyClick(e, Qt.Key.Key_PageUp)
wait(400)
check("PgUp back to clip2", e.text() == "clip2" and str(mpv_path()).endswith("clip2.mkv"), e.text())
QTest.keyClick(e, Qt.Key.Key_PageDown)
wait(400)
check("PgDn forward to clip10", e.text() == "clip10", e.text())

# 8. playback keys (pause, seek, mute)
QTest.keyClick(e, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
wait(200)
check("Ctrl+Space pauses", win.player._mpv.pause is True)
check("Ctrl+Space did not type into box", e.text() == "clip10", e.text())
t0 = win.player._mpv.time_pos or 0
QTest.keyClick(e, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
wait(300)
t1 = win.player._mpv.time_pos or 0
check("Alt+Left seeks back", t1 <= t0, f"{t0:.2f} -> {t1:.2f}")
QTest.keyClick(e, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
wait(300)
t2 = win.player._mpv.time_pos or 0
check("Alt+Right seeks forward", t2 > t1, f"{t1:.2f} -> {t2:.2f}")
QTest.keyClick(e, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
QTest.keyClick(e, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)
wait(200)
QTest.keyClick(e, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
wait(300)
t3 = win.player._mpv.time_pos or 0
check("Alt+Up seeks +30s", t3 >= t2 + 25, f"{t2:.2f} -> {t3:.2f}")
QTest.keyClick(e, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
wait(300)
t4 = win.player._mpv.time_pos or 0
check("Alt+Down seeks -30s", t4 <= t3 - 25, f"{t3:.2f} -> {t4:.2f}")
check("Ctrl+M mutes", win.player._mpv.mute is True)
QTest.keyClick(e, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)

# 9. rename clip10, then the animated GIF, skip the still GIF, then subfolder clip3, then Done
QTest.keyClicks(e, "Middle")
QTest.keyClick(e, Qt.Key.Key_Return)
wait(600)
check("animated GIF shown", e.text() == "clip11" and win.suffix.text() == ".gif", f"{e.text()} {win.suffix.text()}")
check("mpv playing clip11.gif", str(mpv_path()).endswith("clip11.gif"), str(mpv_path()))
wait(2800)  # longer than the GIF: it must loop, not stop
check("animated GIF loops", str(mpv_path()).endswith("clip11.gif") and not win.player._mpv.idle_active
      and win.player._mpv.time_pos is not None, f"{mpv_path()} t={win.player._mpv.time_pos}")
shot("04_gif")
QTest.keyClicks(e, "Loop")
QTest.keyClick(e, Qt.Key.Key_Return)
wait(800)
check("renamed clip11.gif -> Loop.gif", "Loop.gif" in files() and "clip11.gif" not in files(), files())
check("still GIF shown", e.text() == "clip12" and str(mpv_path()).endswith("clip12.gif"), str(mpv_path()))
wait(1500)  # stays on screen instead of ending or reloading
check("still GIF stays loaded", str(mpv_path()).endswith("clip12.gif") and not win.player._mpv.idle_active,
      str(mpv_path()))
QTest.keyClick(e, Qt.Key.Key_PageDown)
wait(400)
check("subfolder file shown", e.text() == "clip3" and "clip3.mp4" in win.info.text() and "sub" in win.info.text(), win.info.text())
QTest.keyClicks(e, "Ending")
QTest.keyClick(e, Qt.Key.Key_Return)
wait(800)
check("subfolder file renamed in place", "sub/Ending.mp4" in files(), files())
check("Done screen", "Done" in win.info.text() and "4 renamed" in win.info.text(), win.info.text())
shot("05_done")

# 10. undo x2
QTest.keyClick(e, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
wait(800)
check("undo restores sub/clip3.mp4", "sub/clip3.mp4" in files() and "sub/Ending.mp4" not in files(), files())
check("undo jumps back with old name", e.text() == "clip3" and e.selectedText() == "clip3", e.text())
QTest.keyClick(e, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
wait(800)
check("second undo restores clip11.gif", "clip11.gif" in files() and "Loop.gif" not in files(), files())
check("on clip11 after undo", e.text() == "clip11", e.text())

# 11. rename again after undo
QTest.keyClicks(e, "Again")
QTest.keyClick(e, Qt.Key.Key_Return)
wait(600)
check("rename after undo works", "Again.gif" in files(), files())

print("\nFinal files:", files())
failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
win.close()
wait(300)
sys.exit(1 if failed else 0)
