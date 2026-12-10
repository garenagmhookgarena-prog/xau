@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=F:\XAUUSD_AI_Suite\venv\Scripts\python.exe

echo ============================================================
echo Running Heavy-Duty Quant ^& ML Research Suite (M5 + M15)
echo  1. Kalman Filter Fair-Value Residual (XAU vs XAG)
echo  2. Liquidity Vacuum Gap (^>=3xATR)
echo  3. Purged ^& Embargoed NN + Uniqueness Weights
echo  4. Split Conformal Prediction + 2,000-Run Block Bootstrap
echo ============================================================
"%PY%" research_quant_heavy.py --mode all --tf ALL --epochs 18

echo.
echo Done!
pause
