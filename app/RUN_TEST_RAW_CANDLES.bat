@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   Testing ICT + Adaptive System on C:\ข้อมูลแท่ง
echo ============================================================
"F:\XAUUSD_AI_Suite\venv\Scripts\python.exe" test_raw_csv_tuning.py
echo.
echo Running 50 Unit Tests...
"F:\XAUUSD_AI_Suite\venv\Scripts\python.exe" -m unittest discover -s tests
pause
