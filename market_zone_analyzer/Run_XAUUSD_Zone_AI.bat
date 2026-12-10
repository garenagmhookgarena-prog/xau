@echo off
title XAUUSDm AI Market Zone Analyzer (qwen3.5:4b)
cd /d "%~dp0"

echo ============================================================
echo   XAUUSDm AI Market Zone Analyzer (Zone-Only)
echo   Default Model: qwen3.5:4b  (or: model xauusd-zone-llm)
echo ============================================================
echo.

where ollama >nul 2>nul
if %errorlevel%==0 (
    curl -s http://127.0.0.1:11434/api/tags >nul 2>nul
    if errorlevel 1 (
        echo [INFO] Starting Ollama service...
        start "" /B ollama serve
        timeout /t 3 /nobreak >nul
    )
)

echo [INFO] Starting analyzer with MT5 + AI Command Box...
echo [TIP]  Type commands here OR in the MT5 chart box:
echo        - refresh
echo        - model xauusd-zone-llm   (or: model qwen3.5:4b)
echo        - minscore 65
echo        - Or ask any Zone-Only question in Thai/English
echo.
"..\work\training-venv\Scripts\python.exe" analyzer.py --interval 30 --llm-model qwen3.5:4b
pause
