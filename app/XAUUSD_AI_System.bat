@echo off
title XAUUSDm AI Full System (Drive D)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launch.ps1"
if errorlevel 1 pause
