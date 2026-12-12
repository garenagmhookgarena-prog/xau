@echo off
cd /d F:\XAUUSD_AI_Suite
F:\XAUUSD_AI_Suite\venv\Scripts\python.exe F:\XAUUSD_AI_Suite\tools\multi_asset_backtester.py %*
if %ERRORLEVEL% EQU 0 (
    start "" "F:\XAUUSD_AI_Suite\app\outputs\backtest_reports\backtest_report_latest.html"
)
pause
