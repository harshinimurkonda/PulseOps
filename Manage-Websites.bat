@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run Start-Windows first to set up PulseOps.
  pause
  exit /b 1
)
.venv\Scripts\python.exe configure.py
if errorlevel 1 pause
