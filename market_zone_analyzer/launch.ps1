$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$suiteRoot = Split-Path -Parent $PSScriptRoot
$env:OLLAMA_MODELS = Join-Path $suiteRoot "ollama_models"
$env:HF_HOME = Join-Path $suiteRoot "hf_cache"
$py = Join-Path $suiteRoot "venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = "C:\เทรนai\work\training-venv\Scripts\python.exe"
}
if (-not (Test-Path $py)) {
    Write-Host "[ERROR] Python venv not found at $py" -ForegroundColor Red
    exit 1
}

# Ensure Ollama server is running on 11434 with Drive F models
$ollamaUp = Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction SilentlyContinue
if (-not $ollamaUp -and (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Starting Ollama server (Drive F models)..." -ForegroundColor Cyan
    Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 350
        if (Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction SilentlyContinue) { break }
    }
}

$oldConn = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
if ($oldConn) {
    $oldConn | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Milliseconds 400
}
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  XAUUSDm Full AI Trading System (Drive F Portable Suite)" -ForegroundColor Yellow
Write-Host "  Folder: $PSScriptRoot"
Write-Host "  Model:  xauusd-zone-llm"
Write-Host "  URL:    http://127.0.0.1:8765"
Write-Host "============================================================" -ForegroundColor Cyan
& $py "standalone_app.py" --port 8765 --interval 60 --llm-model "xauusd-zone-llm"
