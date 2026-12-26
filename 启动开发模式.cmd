@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
if exist "%ROOT%.venv\Scripts\python.exe" (
    "%ROOT%.venv\Scripts\python.exe" "%ROOT%app\main.py"
) else if exist "%ROOT%..\embedded-agent-runtime\.venv\Scripts\python.exe" (
    "%ROOT%..\embedded-agent-runtime\.venv\Scripts\python.exe" "%ROOT%app\main.py"
) else if exist "d:\AI_workspace\杂七杂八\04-AI工具与技能\embedded-agent-runtime\.venv\Scripts\python.exe" (
    "d:\AI_workspace\杂七杂八\04-AI工具与技能\embedded-agent-runtime\.venv\Scripts\python.exe" "%ROOT%app\main.py"
) else (
    echo [ERROR] Python venv not found. Please run scripts\setup_dev_env.ps1 first.
    pause
)
