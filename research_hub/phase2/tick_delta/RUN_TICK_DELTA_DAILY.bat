@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   XAUUSD AI Suite - Tick-Rule Delta daily collection
echo   Store: %~dp0data\   Manifest: %~dp0meta\manifest.jsonl
echo ============================================================
rem --days-back 2: catch up one extra day if the terminal was closed
"F:\XAUUSD_AI_Suite\venv\Scripts\python.exe" collect_tick_rule_delta.py --days-back 2 --tf M5,M15 %*
if errorlevel 1 echo [WARN] collector returned an error - see logs\
rem Do not pause: this script is meant for Task Scheduler.
