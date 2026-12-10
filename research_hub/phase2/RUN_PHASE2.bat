@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   XAUUSD AI Suite - Research Hub PHASE 2
echo   Work Order: %~dp0DEEPSEEK_WORK_ORDER_PHASE2.md
echo   Results:    %~dp0results\
echo ============================================================
if exist "run_phase2.py" (
    "F:\XAUUSD_AI_Suite\venv\Scripts\python.exe" run_phase2.py %*
) else (
    echo [INFO] Ready for DeepSeek. Send DEEPSEEK_WORK_ORDER_PHASE2.md in batches.
)
pause
