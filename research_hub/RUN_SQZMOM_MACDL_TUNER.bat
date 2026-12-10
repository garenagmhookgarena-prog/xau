@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=F:\XAUUSD_AI_Suite\venv\Scripts\python.exe

echo ============================================================
echo Backtest ^& Parameter Tuner: SQZMOM_LB + MACD Leader (M5 + M15)
echo ============================================================
"%PY%" research_sqzmom_macdl_tuner.py --tf ALL

echo.
echo Tuned results saved to research_hub\results\sqzmom_macdl_tuned.json
pause
