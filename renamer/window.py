"""Main window: player + name box, keyboard-driven navigation and renaming."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QSettings, Qt, QTimer
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from .files import collides, scan, target_for, validate_name
from .player import MpvWidget

RETRY_INTERVAL_MS = 100
RETRY_LIMIT = 50  # ~5 s: Windows keeps the file locked until mpv lets go of it

HELP_TEXT = (
    "Enter rename + next  ·  PgDn / Ctrl+Enter skip  ·  PgUp back  ·  Ctrl+Z undo  ·  "
    "Esc reset name  ·  Alt+←/→ ±5s  ·  Alt+↑/↓ ±30s  ·  Ctrl+Space pause  ·  "
    "Ctrl+M mute  ·  Ctrl+O open folder"
)


def _same(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


@dataclass(eq=False)
class RenameOp:
    src: Path
    dst: Path
    record_undo: bool = True
    on_success: Callable[[], None] | None = None
    on_failure: Callable[[], None] | None = None
    attempts: int = 0
    cancelled: bool = False
    done: bool = False


@dataclass
class State:
    folder: Path | None = None
    entries: list[Path] = field(default_factory=list)
    index: int = 0
    renamed: int = 0


class MainWindow(QMainWindow):
    def __init__(self, folder: Path | None = None) -> None:
        super().__init__()
        self.settings = QSettings("media-renamer", "media-renamer")
        self.state = State()
        self.pending: list[RenameOp] = []
        self.undo_stack: list[RenameOp] = []

        self._build_ui()
        self.resize(1100, 760)

        start = folder
        if start is None:
            QTimer.singleShot(0, self.choose_folder)
        else:
            QTimer.singleShot(0, lambda: self.open_folder(start))

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(8, 8, 8, 4)

        self.player = MpvWidget(central)
        self.player.load_failed.connect(lambda msg: self.flash(msg, error=True))
        layout.addWidget(self.player, 1)

        top = QHBoxLayout()
        self.info = QLabel("No folder open")
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        top.addWidget(self.info, 1)

        self.recursive_box = QCheckBox("Include subfolders")
        self.recursive_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.recursive_box.setChecked(self.settings.value("recursive", True, type=bool))
        self.recursive_box.toggled.connect(self._on_recursive_toggled)
        top.addWidget(self.recursive_box)

        open_btn = QPushButton("Open folder…")
        open_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        open_btn.clicked.connect(self.choose_folder)
        top.addWidget(open_btn)
        layout.addLayout(top)

        name_row = QHBoxLayout()
        big = QFont()
        big.setPointSize(18)
        self.edit = QLineEdit()
        self.edit.setFont(big)
        self.edit.setPlaceholderText("Press Ctrl+O to open a folder")
        self.edit.textEdited.connect(lambda _t: self._set_edit_error(False))
        self.edit.installEventFilter(self)
        name_row.addWidget(self.edit, 1)
        self.suffix = QLabel("")
        self.suffix.setFont(big)
        name_row.addWidget(self.suffix)
        layout.addLayout(name_row)

        hint = QLabel(HELP_TEXT)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        layout.addWidget(hint)

        self.setCentralWidget(central)
        self.status = QStatusBar(self)
        self.setStatusBar(self.status)
        self.status_label = QLabel("")
        self.status.addWidget(self.status_label, 1)

    def flash(self, text: str, error: bool = False) -> None:
        self.status_label.setStyleSheet("color: #d33; font-weight: bold;" if error else "color: #3a3;")
        self.status_label.setText(text)

    def _set_edit_error(self, on: bool) -> None:
        self.edit.setStyleSheet("QLineEdit { border: 2px solid #d33; }" if on else "")

    def _focus_name(self) -> None:
        self.edit.setFocus(Qt.FocusReason.OtherFocusReason)
        self.edit.selectAll()

    # ------------------------------------------------------------ keyboard
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self.edit and event.type() == QEvent.Type.KeyPress:
            return self._handle_key(event)  # type: ignore[arg-type]
        return super().eventFilter(obj, event)

    def _handle_key(self, ev: QKeyEvent) -> bool:
        key = ev.key()
        mods = ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        K, M = Qt.Key, Qt.KeyboardModifier
        none, ctrl, alt = M.NoModifier, M.ControlModifier, M.AltModifier

        actions: dict[tuple, Callable[[], None]] = {
            (K.Key_Return, none): self.commit,
            (K.Key_Enter, none): self.commit,
            (K.Key_Return, ctrl): self.next_file,
            (K.Key_Enter, ctrl): self.next_file,
            (K.Key_PageDown, none): self.next_file,
            (K.Key_PageUp, none): self.prev_file,
            (K.Key_Z, ctrl): self.undo,
            (K.Key_Escape, none): self.reset_name,
            (K.Key_Left, alt): lambda: self.player.seek(-5),
            (K.Key_Right, alt): lambda: self.player.seek(5),
            (K.Key_Up, alt): lambda: self.player.seek(30),
            (K.Key_Down, alt): lambda: self.player.seek(-30),
            (K.Key_Space, ctrl): self.player.toggle_pause,
            (K.Key_M, ctrl): self.player.toggle_mute,
            (K.Key_O, ctrl): self.choose_folder,
        }
        action = actions.get((key, mods))
        if action is None:
            return False
        action()
        return True

    # -------------------------------------------------------------- folder
    def choose_folder(self) -> None:
        start = str(self.state.folder or self.settings.value("last_folder", str(Path.home())))
        chosen = QFileDialog.getExistingDirectory(self, "Choose a folder with videos or GIFs", start)
        if chosen:
            self.open_folder(Path(chosen))
        else:
            self._focus_name()

    def _on_recursive_toggled(self, on: bool) -> None:
        self.settings.setValue("recursive", on)
        if self.state.folder is not None:
            self.open_folder(self.state.folder)
        self._focus_name()

    def open_folder(self, folder: Path) -> None:
        folder = Path(folder).resolve()
        try:
            entries = scan(folder, self.recursive_box.isChecked())
        except OSError as e:
            self.flash(f"Cannot read folder: {e}", error=True)
            return
        # Renames still in flight: show them under their new names.
        for i, p in enumerate(entries):
            for op in self.pending:
                if _same(p, op.src):
                    entries[i] = op.dst
        self.state = State(folder=folder, entries=entries)
        self.settings.setValue("last_folder", str(folder))
        self.setWindowTitle(f"Media Renamer — {folder}")
        if not entries:
            self.player.stop()
            self._show_message_state(f"No videos or GIFs found in {folder}")
            return
        self.flash(f"{len(entries)} files in {folder}")
        self.show_index(0)

    # ---------------------------------------------------------- navigation
    def _playable_path(self, path: Path) -> Path:
        """If a rename to *path* is still queued, the file still has its old name."""
        for op in self.pending:
            if _same(op.dst, path):
                return op.src
        return path

    def show_index(self, i: int) -> None:
        st = self.state
        if not st.entries:
            return
        if i >= len(st.entries):
            st.index = len(st.entries)
            self.player.stop()
            self._show_done()
            return
        st.index = max(0, i)
        path = st.entries[st.index]
        self.player.load(self._playable_path(path))
        rel = path.relative_to(st.folder) if st.folder else path
        self.info.setText(f"{st.index + 1} / {len(st.entries)}  ·  {rel}")
        self.edit.setReadOnly(False)
        self.edit.setText(path.stem)
        self.suffix.setText(path.suffix)
        self._set_edit_error(False)
        self._focus_name()

    def _show_done(self) -> None:
        self._show_message_state(
            f"Done — {self.state.renamed} renamed. PgUp to go back, Ctrl+O to open another folder."
        )
        self.edit.setPlaceholderText("All files done — PgUp to go back, Ctrl+O for another folder")

    def _in_done_state(self) -> bool:
        return bool(self.state.entries) and self.state.index >= len(self.state.entries)

    def _show_message_state(self, text: str) -> None:
        self.info.setText(text)
        self.edit.clear()
        self.edit.setReadOnly(True)
        self.suffix.setText("")
        self.centralWidget().update()  # clear the old suffix's pixels
        self.edit.setFocus()

    def _at_file(self) -> bool:
        return 0 <= self.state.index < len(self.state.entries)

    def next_file(self) -> None:
        if self._at_file():
            self.show_index(self.state.index + 1)

    def prev_file(self) -> None:
        if self.state.entries and self.state.index > 0:
            self.show_index(self.state.index - 1)

    def reset_name(self) -> None:
        if self._at_file():
            self.edit.setText(self.state.entries[self.state.index].stem)
            self._set_edit_error(False)
            self._focus_name()

    # ------------------------------------------------------------ renaming
    def _reject(self, msg: str) -> None:
        self.flash(msg, error=True)
        self._set_edit_error(True)
        self.edit.setFocus()

    def commit(self) -> None:
        if not self._at_file():
            return
        st = self.state
        cur = st.entries[st.index]
        stem = self.edit.text()
        if stem == cur.stem:
            self.next_file()
            return
        if any(_same(op.dst, cur) for op in self.pending):
            self._reject("This file is still being renamed — try again in a moment")
            return
        err = validate_name(stem)
        if err:
            self._reject(err)
            return
        dst = target_for(cur, stem)
        if collides(cur, dst, {op.dst for op in self.pending}):
            self._reject(f"'{dst.name}' already exists in this folder")
            return

        op = RenameOp(src=cur, dst=dst)
        st.entries[st.index] = dst
        self.pending.append(op)
        self.undo_stack.append(op)
        self.next_file()  # next file is playing before the rename happens
        QTimer.singleShot(0, lambda: self._attempt(op))

    def _attempt(self, op: RenameOp) -> None:
        if op.cancelled:
            return
        op.attempts += 1
        try:
            if collides(op.src, op.dst):  # re-check right before touching disk
                raise FileExistsError(f"'{op.dst.name}' already exists")
            os.rename(op.src, op.dst)
        except PermissionError as e:
            if op.attempts < RETRY_LIMIT:  # file still locked by mpv / another app
                QTimer.singleShot(RETRY_INTERVAL_MS, lambda: self._attempt(op))
                return
            self._rename_failed(op, e)
        except OSError as e:
            self._rename_failed(op, e)
        else:
            op.done = True
            self.pending.remove(op)
            if op.record_undo:
                self.state.renamed += 1
                self.flash(f"Renamed  {op.src.name}  →  {op.dst.name}")
                if self._in_done_state():
                    self._show_done()  # last rename finishes after the Done screen appears
            if op.on_success:
                op.on_success()

    def _replace_entry(self, old: Path, new: Path) -> int | None:
        for i, p in enumerate(self.state.entries):
            if _same(p, old):
                self.state.entries[i] = new
                return i
        return None

    def _rename_failed(self, op: RenameOp, err: Exception) -> None:
        if op in self.pending:
            self.pending.remove(op)
        if op in self.undo_stack:
            self.undo_stack.remove(op)
        if op.record_undo:
            i = self._replace_entry(op.dst, op.src)
            if i is not None and i == self.state.index:
                self.show_index(i)  # refresh the box with the real name
        self.flash(f"Could not rename {op.src.name}: {err}", error=True)
        if op.on_failure:
            op.on_failure()

    def undo(self) -> None:
        if not self.undo_stack:
            self.flash("Nothing to undo", error=True)
            return
        op = self.undo_stack.pop()

        if not op.done:  # still queued: just cancel it
            op.cancelled = True
            if op in self.pending:
                self.pending.remove(op)
            i = self._replace_entry(op.dst, op.src)
            self.flash(f"Cancelled rename of {op.src.name}")
            if i is not None:
                self.show_index(i)
            return

        if collides(op.dst, op.src, {p.dst for p in self.pending}):
            self.undo_stack.append(op)
            self.flash(f"Cannot undo: '{op.src.name}' exists again", error=True)
            return

        # Release the file first (Windows locks files that mpv has open).
        self.player.stop()
        resume = self.state.index

        def ok() -> None:
            self.state.renamed -= 1
            i = self._replace_entry(op.dst, op.src)
            self.flash(f"Undone: {op.dst.name}  →  {op.src.name}")
            self.show_index(i if i is not None else resume)

        def fail() -> None:
            self.undo_stack.append(op)
            self.show_index(resume)

        reverse = RenameOp(src=op.dst, dst=op.src, record_undo=False, on_success=ok, on_failure=fail)
        self.pending.append(reverse)
        QTimer.singleShot(0, lambda: self._attempt(reverse))

    # -------------------------------------------------------------- closing
    def closeEvent(self, event) -> None:  # noqa: N802
        self.player.stop()
        # Give queued renames a last synchronous chance once mpv released files.
        for op in list(self.pending):
            if not op.cancelled:
                try:
                    if not collides(op.src, op.dst):
                        os.rename(op.src, op.dst)
                except OSError:
                    pass
        self.player.shutdown()
        super().closeEvent(event)
