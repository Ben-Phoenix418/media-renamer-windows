@echo off
rem Double-click to start Media Renamer (native Windows build).
rem The first run installs it to %LOCALAPPDATA%\MediaRenamer.
rem After changing the code, run "Install or update.bat".
set "APP=%LOCALAPPDATA%\MediaRenamer"
if not exist "%APP%\.venv\Scripts\pythonw.exe" goto install
if not exist "%APP%\libmpv-2.dll" goto install
goto run

:install
echo First run: installing Media Renamer...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\install.ps1"
if errorlevel 1 (
    echo.
    echo Install failed - see the message above.
    pause
    exit /b 1
)

:run
start "" /D "%APP%" "%APP%\.venv\Scripts\pythonw.exe" -m renamer %*
