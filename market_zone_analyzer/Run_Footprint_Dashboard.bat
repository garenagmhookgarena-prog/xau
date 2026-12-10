@echo off
title XAUUSDm Order Flow Footprint Dashboard
cd /d "%~dp0"
echo ============================================================
echo   XAUUSDm Order Flow Footprint Dashboard (Tick-Rule Proxy)
echo   URL: http://127.0.0.1:8765
echo ============================================================
echo.
"..\work\training-venv\Scripts\python.exe" footprint_dashboard.py --port 8765
pause
