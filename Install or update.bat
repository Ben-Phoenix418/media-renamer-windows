@echo off
rem Installs Media Renamer, or refreshes the installed copy after code changes.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\install.ps1"
echo.
pause
