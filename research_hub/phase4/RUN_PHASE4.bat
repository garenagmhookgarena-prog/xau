@echo off
REM Phase 4 — Quant / Neural Ensemble / SQZMOM+MACDL / Execution research
REM Writes phase4\results\phase4_summary.json + PHASE4_FINAL_REPORT_TH.md
setlocal
cd /d "%~dp0"

set PY=F:\XAUUSD_AI_Suite\venv\Scripts\python.exe
if not exist "%PY%" set PY=python

echo [1/2] running Phase 4 computations (purged 5-fold WF, both TFs) ...
"%PY%" -u run_phase4.py --tf ALL --tasks all --folds 5 --epochs 16
if errorlevel 1 goto :fail

echo [2/2] writing Thai master report ...
"%PY%" write_phase4_report.py
if errorlevel 1 goto :fail

echo.
echo DONE - see phase4\results\PHASE4_FINAL_REPORT_TH.md
goto :eof

:fail
echo.
echo FAILED - check the output above
exit /b 1
