@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   XAUUSD AI Suite - Research Hub Launcher
echo   Work Order: %~dp0DEEPSEEK_WORK_ORDER.md
echo   Results:    %~dp0results\
echo ============================================================
if exist "results\run_research.py" (
    "F:\XAUUSD_AI_Suite\venv\Scripts\python.exe" "results\run_research.py"
) else (
    echo [INFO] Waiting for DeepSeek to generate research scripts in %~dp0
    echo [INFO] Send DEEPSEEK_WORK_ORDER.md to DeepSeek to begin.
)
pause
