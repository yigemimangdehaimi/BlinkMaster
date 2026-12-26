$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# Find Python 3.13/3.12 executable explicitly (avoid Windows Store stub)
$SysPyCandidates = @(
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
)
$SysPy = $SysPyCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $SysPy) {
    throw "Python 3.12/3.13 not found under %LOCALAPPDATA%\Programs\Python. Please install Python 3.13 first."
}

$VenvDir = Join-Path $Root ".venv"
if (-not (Test-Path $VenvDir)) {
    Write-Host "=== [1/3] Creating local .venv ===" -ForegroundColor Cyan
    & $SysPy -m venv $VenvDir
}
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"

Write-Host "=== [2/3] Installing Python dependencies via Tuna PyPI mirror ===" -ForegroundColor Cyan
$CacheDir = Join-Path $Root ".pip_cache"
$env:PIP_CACHE_DIR = $CacheDir
& $VenvPy -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
& $VenvPy -m pip install --only-binary=:all: -i https://pypi.tuna.tsinghua.edu.cn/simple -r (Join-Path $Root "requirements.txt")
if (Test-Path $CacheDir) { Remove-Item -Recurse -Force $CacheDir -ErrorAction SilentlyContinue }

Write-Host "=== [3/3] Installing frontend dependencies via npmmirror ===" -ForegroundColor Cyan
Set-Location (Join-Path $Root "ui")
npm.cmd install --registry=https://registry.npmmirror.com --no-audit --no-fund

Write-Host "`n=== Done! Running environment doctor ===" -ForegroundColor Green
Set-Location $Root
& $VenvPy (Join-Path $Root "scripts\env_doctor.py")
