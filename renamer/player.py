"""A QWidget that hosts an embedded libmpv player."""

from __future__ import annotations

from pathlib import Path

import mpv
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget


class MpvWidget(QWidget):
    #: emitted on the GUI thread when mpv reports an error loading a file
    load_failed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumSize(480, 270)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet("background: black;")

        self._mpv = mpv.MPV(
            wid=str(int(self.winId())),
            # Keyboard stays with the Qt name box; mpv never handles keys.
            input_default_bindings=False,
            input_vo_keyboard=False,
            osc=True,
            script_opts="osc-idlescreen=no",  # no "Drop files here" logo when stopped
            keep_open="yes",
            loop_file="inf",
            image_display_duration="inf",  # still (one-frame) GIFs just stay on screen
            hr_seek="yes",
            idle="yes",
            force_window="yes",
        )

        @self._mpv.event_callback("end-file")
        def _on_end(event):  # runs on mpv's event thread
            data = getattr(event, "data", None)
            reason = getattr(data, "reason", None)
            if reason is not None and int(reason) == mpv.MpvEventEndFile.ERROR:
                self.load_failed.emit("mpv could not play this file")

    # --- controls -----------------------------------------------------------
    def load(self, path: Path) -> None:
        self._mpv.pause = False
        self._mpv.loadfile(str(path), "replace")

    def stop(self) -> None:
        self._mpv.command("stop")

    def seek(self, seconds: float) -> None:
        try:
            self._mpv.seek(seconds, "relative")
        except SystemError:
            pass  # nothing loaded / not seekable yet

    def toggle_pause(self) -> None:
        self._mpv.pause = not self._mpv.pause

    def toggle_mute(self) -> None:
        self._mpv.mute = not self._mpv.mute

    def shutdown(self) -> None:
        try:
            self._mpv.terminate()
        except Exception:
            pass
