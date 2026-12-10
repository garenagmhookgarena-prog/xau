$ErrorActionPreference = "Stop"
$suite = Split-Path -Parent $MyInvocation.MyCommand.Path
$ollamaModels = Join-Path $suite "ollama_models"
$hfCache      = Join-Path $suite "hf_cache"
$appBat       = Join-Path $suite "app\XAUUSD_AI_System.bat"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  XAUUSD AI Suite - Post Windows Reinstall Setup" -ForegroundColor Yellow
Write-Host "  Suite Root: $suite"
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Persistent User Environment Variables (no C:\ dependency)
[Environment]::SetEnvironmentVariable("OLLAMA_MODELS", $ollamaModels, "User")
[Environment]::SetEnvironmentVariable("HF_HOME", $hfCache, "User")
$env:OLLAMA_MODELS = $ollamaModels
$env:HF_HOME = $hfCache
Write-Host "[OK] Set OLLAMA_MODELS = $ollamaModels" -ForegroundColor Green
Write-Host "[OK] Set HF_HOME       = $hfCache" -ForegroundColor Green

# 2. Optional compatibility junction for Ollama default folder if C:\Users\<user>\.ollama\models doesn't exist
$userOllama = Join-Path $env:USERPROFILE ".ollama"
if (-not (Test-Path $userOllama)) { New-Item -ItemType Directory -Path $userOllama -Force | Out-Null }
$userOllamaModels = Join-Path $userOllama "models"
if (-not (Test-Path $userOllamaModels)) {
    cmd /c mklink /J "`"$userOllamaModels`"" "`"$ollamaModels`"" | Out-Null
    Write-Host "[OK] Linked $userOllamaModels -> $ollamaModels" -ForegroundColor Green
}

# 3. Check Python & Ollama availability on fresh Windows
$pyExe = Join-Path $suite "venv\Scripts\python.exe"
$pyOk = $false
if (Test-Path $pyExe) {
    try { & $pyExe -c "import sys; print(sys.version)" | Out-Null; $pyOk = $true } catch {}
}
if ($pyOk) {
    Write-Host "[OK] Portable venv Python works: $pyExe" -ForegroundColor Green
} else {
    Write-Host "[WARN] Base Python on C:\ may need reinstall (same Python 3.12 version) or recreate venv with:" -ForegroundColor Yellow
    Write-Host "       python -m venv `"$suite\venv`"" -ForegroundColor Gray
    Write-Host "       `"$suite\venv\Scripts\pip install -r `"$suite\app\requirements.txt`"" -ForegroundColor Gray
}

if (Get-Command ollama -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Ollama installed. Restart Ollama app so it picks up OLLAMA_MODELS." -ForegroundColor Green
} else {
    Write-Host "[WARN] Ollama not found on fresh Windows. Install Ollama from https://ollama.com" -ForegroundColor Yellow
}

# 4. Create Desktop shortcut to XAUUSD_AI_System.bat
try {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $lnk = Join-Path $desktop "XAUUSD AI System.lnk"
    $ws = New-Object -ComObject WScript.Shell
    $sc = $ws.CreateShortcut($lnk)
    $sc.TargetPath = $appBat
    $sc.WorkingDirectory = Split-Path $appBat -Parent
    $sc.Save()
    Write-Host "[OK] Desktop shortcut created: $lnk" -ForegroundColor Green
} catch {
    Write-Host "[WARN] Could not create Desktop shortcut: $($_.Exception.Message)" -ForegroundColor Yellow
}

Write-Host "`nDone! Make sure MT5 is installed/logged in, then double-click 'XAUUSD AI System' on Desktop." -ForegroundColor Cyan
