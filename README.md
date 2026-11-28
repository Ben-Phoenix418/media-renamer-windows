# Media Renamer (Windows)

A keyboard-only video and GIF renamer for Windows. Open a folder and the first file starts playing, with its name already selected in the text box. Type a new name and press **Enter**. The next file starts playing while the previous one is renamed in the background.

Built with Python, PySide6 and libmpv (`python-mpv`).

## Install
1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/).
2. Download or clone this repository.
3. Double-click **`Media Renamer.bat`**. The first run installs everything, then the app starts.

The installer (`installer/install.ps1`):
1. Copies the app to `%LOCALAPPDATA%\MediaRenamer`.
2. Creates a Python venv there and installs the requirements.
3. Downloads `libmpv-2.dll` from [shinchiro/mpv-winbuild-cmake](https://github.com/shinchiro/mpv-winbuild-cmake/releases).
4. Adds a **Media Renamer** shortcut to the Desktop and the Start menu.

After that:
- Start the app from the Desktop or Start menu shortcut. No console window opens.
- Drop a folder (or a video or GIF) onto the shortcut to open it directly.
- After pulling new code, run **`Install or update.bat`** to refresh the installed copy.

To uninstall, delete `%LOCALAPPDATA%\MediaRenamer` and the two shortcuts.

## Keys
The text box always keeps focus, so every control is a key combination that never gets in the way of typing.

| Key | Action |
|---|---|
| Enter | Rename and go to the next file. With the name unchanged, it just skips. |
| PgDn / Ctrl+Enter | Skip to next file |
| PgUp | Previous file |
| Ctrl+Z | Undo last rename (repeatable) |
| Esc | Reset the box to the current name |
| Alt+← / Alt+→ | Seek −5 s / +5 s |
| Alt+↓ / Alt+↑ | Seek −30 s / +30 s |
| Ctrl+Space | Pause / resume |
| Ctrl+M | Mute |
| Ctrl+O | Open another folder |

## Behaviour
- Supported files: `.mp4 .mkv .avi .mov .webm .m4v .wmv .flv .mpg .mpeg .ts .m2ts .mts .3gp .ogv .gif`. Animated GIFs loop; still GIFs stay on screen.
- The extension is hidden and kept automatically.
- If the new name already exists, nothing is renamed. You get a red error and the text stays so you can fix it. Names that differ only in upper/lower case count as the same file, as Windows treats them.
- Names that Windows doesn't allow are rejected: `<>:"/\|?*`, trailing dots or spaces, and reserved names like `CON`.
- Windows locks a file while it's playing. The renamer waits for mpv to release the previous file and retries for up to about 5 s.
- "Include subfolders" scans recursively. Each file is renamed inside its own folder.
- Files are sorted naturally, so `clip2` comes before `clip10`.

## Running from source
```powershell
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
# put libmpv-2.dll in this folder, or set MPV_DLL_DIR to its folder
.venv\Scripts\python -m renamer [folder]
```

## Tests
```powershell
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

The end-to-end GUI test drives the real app with simulated keystrokes, checks the files on disk and saves screenshots. It needs `ffmpeg` on PATH to make the sample clips:
```powershell
.venv\Scripts\python tests\make_clips.py clips
.venv\Scripts\python tests\e2e_gui.py clips
```
A window opens for about 15 s; don't type while it runs. The clips are copied to `work\` first, so the originals are never touched.

## License
MIT. See [LICENSE](LICENSE).

libmpv, which the installer downloads, is a separate project under its own license (LGPL/GPL); it is not part of this repository.
