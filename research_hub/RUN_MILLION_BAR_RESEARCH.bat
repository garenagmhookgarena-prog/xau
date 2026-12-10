@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=F:\XAUUSD_AI_Suite\venv\Scripts\python.exe

echo ============================================================
echo XAUUSD AI Suite - Central Million-Bar Research Command
echo Dataset: C:\ข้อมูลแท่ง\XAUUSD_M5.csv (1.4M+ bars)
echo ============================================================
"%PY%" run_million_bar_research.py %*

echo.
echo Done!
pause
