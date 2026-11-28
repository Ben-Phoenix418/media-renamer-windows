"""Windows setup that must happen before Qt / libmpv are loaded."""

from __future__ import annotations

import ctypes
import locale
import os
import sys
from pathlib import Path


def before_qt() -> None:
    # Own taskbar identity, so Windows shows our icon instead of Python's.
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MediaRenamer.App")
    except (AttributeError, OSError):
        pass

    # Let `import mpv` find libmpv-2.dll next to the app or in MPV_DLL_DIR.
    candidates = [
        os.environ.get("MPV_DLL_DIR"),
        str(Path(__file__).resolve().parent.parent),
        str(Path(sys.executable).resolve().parent),
    ]
    for d in candidates:
        if d and Path(d).is_dir():
            os.add_dll_directory(d)
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


def after_qt() -> None:
    # libmpv refuses to initialise unless LC_NUMERIC is "C"; Qt may have changed it.
    locale.setlocale(locale.LC_NUMERIC, "C")
