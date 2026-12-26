$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

# Auto-resolve Python venv (project-local -> sibling runtime -> original host venv)
$VenvCandidates = @(
    (Join-Path $Root ".venv"),
    (Join-Path (Split-Path -Parent $Root) "embedded-agent-runtime\.venv"),
    "d:\AI_workspace\杂七杂八\04-AI工具与技能\embedded-agent-runtime\.venv"
)
$VenvDir = $VenvCandidates | Where-Object { Test-Path (Join-Path $_ "Scripts\python.exe") } | Select-Object -First 1
if (-not $VenvDir) {
    throw "No Python venv found. Run scripts\setup_dev_env.ps1 first."
}
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"
Write-Host "Using venv: $VenvDir" -ForegroundColor DarkGray

Write-Host "=== [1/4] Building offline Vite + Monaco frontend ===" -ForegroundColor Cyan
$BuildTmp = Join-Path $Root ".build_tmp"
New-Item -ItemType Directory -Force -Path $BuildTmp | Out-Null
$env:TEMP = $BuildTmp
$env:TMP = $BuildTmp
Set-Location (Join-Path $Root "ui")
npm.cmd run build
$ec = $LASTEXITCODE
if (Test-Path $BuildTmp) { Remove-Item -Recurse -Force $BuildTmp -ErrorAction SilentlyContinue }
if ($ec -ne 0) { throw "Frontend build failed" }

Write-Host "=== [2/4] Generating icon assets ===" -ForegroundColor Cyan
& $VenvPy (Join-Path $Root "packaging\generate_icon.py")
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed" }

Write-Host "=== [3/4] Freezing standalone 点灯大师.exe (PyInstaller --onedir) ===" -ForegroundColor Cyan
$PyiTmp = Join-Path $Root ".pyi_tmp"
New-Item -ItemType Directory -Force -Path $PyiTmp | Out-Null
$env:TEMP = $PyiTmp
$env:TMP = $PyiTmp
$env:PYINSTALLER_CONFIG_DIR = $PyiTmp
Set-Location $Root
& $VenvPy -m PyInstaller "packaging\BlinkMaster.spec" --noconfirm --clean
$pec = $LASTEXITCODE
if (Test-Path $PyiTmp) { Remove-Item -Recurse -Force $PyiTmp -ErrorAction SilentlyContinue }
if ($pec -ne 0) { throw "PyInstaller build failed" }

Write-Host "=== [4/4] Running frozen EXE --self-test ===" -ForegroundColor Cyan
$Exe = Join-Path $Root "dist\BlinkMaster\点灯大师.exe"
$p = Start-Process -FilePath $Exe -ArgumentList "--self-test" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "Frozen EXE self-test failed (exit $($p.ExitCode))" }

Write-Host "`nSUCCESS: $Exe" -ForegroundColor Green
