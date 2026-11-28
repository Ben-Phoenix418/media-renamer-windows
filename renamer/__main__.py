"""Entry point: python -m renamer [folder]"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from . import platform_setup

ICON = Path(__file__).resolve().parent / "assets" / "icon.png"


def _show_fatal(title: str, text: str) -> None:
    """Show an error dialog. Under pythonw (the launcher) there is no console."""
    from PySide6.QtWidgets import QApplication, QMessageBox

    if QApplication.instance() is None:
        QApplication(sys.argv[:1])
    box = QMessageBox(QMessageBox.Icon.Critical, title, text)
    box.exec()


def main() -> int:
    platform_setup.before_qt()

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setApplicationName("Media Renamer")
    app.setWindowIcon(QIcon(str(ICON)))
    platform_setup.after_qt()

    try:
        from .window import MainWindow  # imports mpv, which needs LC_NUMERIC=C
    except OSError as e:  # libmpv not found
        hint = "Put libmpv-2.dll next to the app (run 'Install or update.bat' again)."
        _show_fatal("Media Renamer — libmpv missing", f"{e}\n\n{hint}")
        return 1

    def excepthook(etype, value, tb):
        text = "".join(traceback.format_exception(etype, value, tb))
        sys.__stderr__ and sys.__stderr__.write(text)
        _show_fatal("Media Renamer — error", text[-3000:])

    sys.excepthook = excepthook

    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if folder is not None and folder.is_file():
        folder = folder.parent  # a video dropped on the launcher: open its folder
    win = MainWindow(folder)
    win.show()
    win.raise_()
    win.activateWindow()  # so typing goes straight into the name box
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
