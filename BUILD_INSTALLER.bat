@echo off
title Build XAUUSD AI Terminal & Setup EXE
echo Building XAUUSD_AI_Terminal.exe and XAUUSD_AI_Suite_Setup.exe...
"F:\XAUUSD_AI_Suite\venv\Scripts\python.exe" "F:\XAUUSD_AI_Suite\installer\build_exe.py"
if %ERRORLEVEL% NEQ 0 (
    echo Build FAILED!
    pause
    exit /b %ERRORLEVEL%
)
echo.
echo Build COMPLETE!
echo   App EXE   : F:\XAUUSD_AI_Suite\app\XAUUSD_AI_Terminal.exe
echo   Setup EXE : F:\XAUUSD_AI_Suite\XAUUSD_AI_Suite_Setup.exe
pause
