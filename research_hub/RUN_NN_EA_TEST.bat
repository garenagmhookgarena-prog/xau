@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=F:\XAUUSD_AI_Suite\venv\Scripts\python.exe

echo ============================================================
echo Neural Network (ZoneTimeSeriesNet) + Master Wyckoff EA Test
echo ============================================================
"%PY%" run_nn_ea_test.py
pause
