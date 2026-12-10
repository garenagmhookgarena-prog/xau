@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_reinstall.ps1"
git -C "%~dp0." config core.hooksPath tools/hooks 2>nul
pause
