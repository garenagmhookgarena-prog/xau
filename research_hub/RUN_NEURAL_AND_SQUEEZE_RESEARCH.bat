@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=F:\XAUUSD_AI_Suite\venv\Scripts\python.exe

echo ============================================================
echo [1/4] Research: Price Compression / Squeeze Before Explosion
echo ============================================================
"%PY%" research_squeeze_explosion.py --tf ALL

echo.
echo ============================================================
echo [2/4] Research: Time-Decay ^& Trend-Shift Timing
echo ============================================================
"%PY%" research_time_decay.py --tf ALL

echo.
echo ============================================================
echo [3/4] Research: Neural Net Ablation (MT5 Multi-Asset Cache)
echo ============================================================
"%PY%" research_nn_ablation.py --tf ALL --source mt5_cache --epochs 15

echo.
echo ============================================================
echo [4/4] Train Full ZoneTimeSeriesNet (CSV 50k M5 + 15k M15)
echo ============================================================
"%PY%" research_neural_net.py --tf ALL --source csv --epochs 25

echo.
echo Done! Results saved under research_hub\results\
pause
