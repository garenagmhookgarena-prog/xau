@echo off
title XAUUSDm AI Zone & Footprint Standalone App
cd /d "%~dp0"
echo Starting XAUUSDm AI Zone & Footprint App...
echo URL: http://127.0.0.1:8765
echo.
"..\work\training-venv\Scripts\python.exe" standalone_app.py --port 8765 --interval 30 --llm-model qwen3.5:4b
if errorlevel 1 pause
